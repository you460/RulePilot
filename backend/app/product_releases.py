"""Local product release selection. The official five command contracts stay explicit."""
import argparse
from contextlib import ExitStack, contextmanager
import json
import os
from pathlib import Path
import sqlite3
import subprocess
import sys

from app.cli import runtime
from app.cli.build import load_build
from app.protocol.io import loads


INDEX = runtime.ROOT / "runtime/workbench-releases/index.sqlite"


@contextmanager
def registry():
    INDEX.parent.mkdir(parents=True, exist_ok=True)
    db = sqlite3.connect(INDEX, timeout=20)
    db.row_factory = sqlite3.Row
    try:
        db.execute("""CREATE TABLE IF NOT EXISTS releases (
            id TEXT PRIMARY KEY, baseline TEXT NOT NULL, candidate TEXT NOT NULL,
            gate TEXT NOT NULL, active TEXT NOT NULL, revision INTEGER NOT NULL)""")
        yield db
        db.commit()
    finally:
        db.close()


def read_receipt(filename):
    path = runtime.safe_path(filename)
    with pinned_receipt(path) as (raw, config):
        receipt = loads(raw)
        if receipt.get("status") != "complete":
            raise ValueError("构建收据未完成")
        root = runtime.safe_path(receipt["path"])
        loaded = load_build(root, config=path.with_name("config.json"), expected_root_sha256=receipt["root_sha256"])
        if dict(loaded.artifact_versions) != dict(receipt["artifact_versions"]):
            raise ValueError("收据的产物版本与实际清单不符")
    return {"receipt": str(path), "path": str(root), "root": loaded.root_sha256,
            "versions": dict(loaded.artifact_versions),
            "receipt_sha256": runtime.sha(raw), "config_sha256": runtime.sha(config)}


@contextmanager
def pinned_receipt(path):
    with ExitStack() as stack:
        directories = runtime.DirectoryLocks(stack)
        raw = stack.enter_context(runtime.locked_file(path, directories=directories))
        cfg = stack.enter_context(runtime.locked_file(path.with_name("config.json"), directories=directories))
        yield raw, cfg


def check_reference(entry):
    if read_receipt(entry["receipt"]) != entry:
        raise ValueError("登记的收据或配置已变更")


def register(baseline, candidate, gate):
    # Only called by the local evaluation-side operator, never by the HTTP API.
    key = candidate["root"]
    report = loads(runtime.read_bytes(Path(candidate["path"]) / "iteration_report.json"))
    if (report["base_artifact_sha256"] != baseline["root"] or
            loads(runtime.read_bytes(candidate["receipt"])).get("parent_root_sha256") != baseline["root"] or
            gate["baseline"] != baseline["root"] or gate["candidate"] != key):
        raise ValueError("候选父版本或评估版本不符")
    values = tuple(json.dumps(x, sort_keys=True) for x in (baseline, candidate, gate))
    with registry() as db:
        db.execute("BEGIN IMMEDIATE")
        old = db.execute("SELECT baseline,candidate,gate FROM releases WHERE id=?", (key,)).fetchone()
        if old is not None and tuple(old) != values:
            raise ValueError("此候选已有不同登记记录")
        if old is None:
            db.execute("INSERT INTO releases VALUES(?,?,?,?,'baseline',0)", (key, *values))
    return key


def view(row):
    base, candidate = (json.loads(row[k]) for k in ("baseline","candidate"))
    return {"id": row["id"], "baseline": base["root"], "candidate": candidate["root"],
            "gate": json.loads(row["gate"]), "active": row["active"], "revision": row["revision"]}


def list_releases():
    with registry() as db:
        return [view(row) for row in db.execute("SELECT * FROM releases ORDER BY rowid DESC")]


def lookup(db, key):
    row = db.execute("SELECT * FROM releases WHERE id=?", (key,)).fetchone()
    if row is None:
        raise KeyError("未找到已登记的候选")
    return row


def select(key, target, revision):
    if target not in ("baseline", "candidate"):
        raise ValueError("选择的版本无效")
    with registry() as db:
        db.execute("BEGIN IMMEDIATE")
        row = lookup(db, key)
        if row["revision"] != revision:
            raise ValueError("版本选择已更新，请刷新后核对")
        if target == "candidate" and not json.loads(row["gate"])["eligible"]:
            raise ValueError("本机验证门槛未通过")
        check_reference(json.loads(row[target]))
        if row["active"] != target:
            db.execute("UPDATE releases SET active=?,revision=revision+1 WHERE id=?", (target, key))
        return view(lookup(db, key))


def run_active(key, command, source, output, targets=None):
    if command not in ("infer", "annotate") or (command == "annotate") != bool(targets):
        raise ValueError("审核或标注入口参数不符")
    with registry() as db:
        row = lookup(db, key)
        entry = json.loads(row[row["active"]])
        revision = row["revision"]
    args = [sys.executable, "-B", "-X", "utf8", "-m", "app.cli", command,
            "--input", str(Path(source).resolve()), "--artifacts", entry["path"], "--out", str(Path(output).resolve())]
    if targets:
        args.extend(("--targets", str(Path(targets).resolve())))
    env = {**os.environ, "RULEPILOT_BUILD_RECEIPT": entry["receipt"]}
    with pinned_receipt(Path(entry["receipt"])) as (raw, config):
        if (runtime.sha(raw), runtime.sha(config)) != (entry["receipt_sha256"], entry["config_sha256"]):
            raise ValueError("登记的收据或配置已变更")
        child = subprocess.run(args, cwd=runtime.ROOT / "backend", env=env, capture_output=True)
    if child.returncode:
        raise ValueError((child.stderr or child.stdout).decode("utf8", errors="replace"))
    result = json.loads(child.stdout)
    trace = loads(runtime.read_bytes(result["trace"]))
    if trace["root_sha256"] != entry["root"]:
        raise ValueError("执行轨迹与所选活动版本不符")
    return dict(result, release_id=key, revision=revision, root_sha256=entry["root"])


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("command", choices=("infer", "annotate"))
    parser.add_argument("--release", required=True)
    parser.add_argument("--input", required=True)
    parser.add_argument("--out", required=True)
    parser.add_argument("--targets")
    args = parser.parse_args()
    print(json.dumps(run_active(args.release, args.command, args.input, args.out, args.targets)))


if __name__ == "__main__":
    main()

