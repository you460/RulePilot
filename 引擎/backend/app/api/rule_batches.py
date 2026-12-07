"""Durable batch membership and attempt ownership for the local build workbench."""
from contextlib import contextmanager
from dataclasses import dataclass
from hashlib import sha256
import json
import sqlite3
from threading import Lock
from uuid import UUID, uuid4

from fastapi import APIRouter, Depends, HTTPException
from app.api import builds
from app.cli import official, runtime


router = APIRouter(prefix="/rule-batches", dependencies=[Depends(builds.local_workbench)])
STATES = ("pending", "unavailable", "working", "failed", "complete", "unconfirmed")
_active = set()
_lock = Lock()


@contextmanager
def database():
    folder = builds.JOBS.parent / "rule-batches"
    folder.mkdir(parents=True, exist_ok=True)
    db = sqlite3.connect(runtime.safe_path(folder) / "index.sqlite", timeout=20)
    db.row_factory = sqlite3.Row
    try:
        db.executescript("""
            CREATE TABLE IF NOT EXISTS batches (
                id TEXT PRIMARY KEY, created TEXT NOT NULL, source TEXT NOT NULL, release TEXT NOT NULL);
            CREATE TABLE IF NOT EXISTS members (
                batch TEXT, rule TEXT, version TEXT NOT NULL, title TEXT NOT NULL,
                available INTEGER NOT NULL, first_job TEXT NOT NULL UNIQUE, PRIMARY KEY(batch,rule));
            CREATE TABLE IF NOT EXISTS attempts (
                job TEXT PRIMARY KEY, batch TEXT NOT NULL, rule TEXT NOT NULL, parent TEXT UNIQUE);
            CREATE TABLE IF NOT EXISTS denied (
                batch TEXT, rule TEXT, request TEXT, reason TEXT NOT NULL, PRIMARY KEY(batch,rule,request));
        """)
        yield db
        db.commit()
    finally:
        db.close()


def release_digest(files):
    encoded = json.dumps([sorted(files.items()), builds.CONFIG], sort_keys=True).encode()
    return sha256(encoded).hexdigest()


def current_release():
    return release_digest({name: sha256((runtime.ROOT / name).read_bytes()).hexdigest()
                           for name in runtime.PROJECT_FILES})


@router.get("")
def list_batches():
    with database() as db:
        return {"items": [dict(row) for row in db.execute("SELECT * FROM batches ORDER BY created DESC")]}


@router.post("/{batch_id}")
def create(batch_id: UUID):
    key = str(batch_id)
    with database() as db:
        db.execute("BEGIN IMMEDIATE")
        if not db.execute("SELECT 1 FROM batches WHERE id=?", (key,)).fetchone():
            source = official.sources()[official.RULE_FILES["R007"]]
            records = [json.loads(line) for line in source.splitlines() if line.strip()]
            if sorted(row["rule_id"] for row in records) != [f"R{i:03}" for i in range(1, 61)]:
                raise HTTPException(409, "官方规则源缺项或含重复 ID")
            db.execute("INSERT INTO batches VALUES(?,?,?,?)",
                       (key, builds.timestamp(), sha256(source).hexdigest(), current_release()))
            db.executemany("INSERT INTO members VALUES(?,?,?,?,?,?)",
                           [(key, r["rule_id"], r["version"], r["title"],
                             (r["rule_id"], r["version"]) in runtime.ARTIFACT_KEYS, str(uuid4())) for r in records])
    return detail(batch_id)


def verified_attempt(member, attempt, release, tool):
    key = attempt["job"]
    result = {"job_id": key, "parent": attempt["parent"], "status": "unconfirmed"}
    try:
        job = builds.status(UUID(key))
        if (job["rule_id"], job["rule_version"], job.get("retry_of")) != (
                member["rule"], member["version"], attempt["parent"]):
            raise ValueError("任务身份与批次记录不符")
        if job["status"] == "complete":
            folder = builds.JOBS / key / "build"
            receipt = json.loads(runtime.safe_path(folder.parent / "stdout.json").read_bytes())
            manifest = runtime.safe_path(folder / "artifact_manifest.json").read_bytes()
            entry, = json.loads(manifest)["entries"]
            if (job["exit_code"] != 0 or job["entry"] != entry or entry["rule_id"] != member["rule"]
                    or entry["rule_version"] != member["version"] or job["root_sha256"] != tool.tree_digest(folder)
                    or entry["path"] != f"engine/{member['rule']}/{member['version']}"
                    or entry["sha256"] != tool.path_digest(folder / entry["path"])
                    or receipt["status"] != "complete" or receipt["reused"] is not False
                    or receipt["path"] != str(folder) or receipt["root_sha256"] != job["root_sha256"]
                    or receipt["artifact_versions"] != [[runtime.ARTIFACT_KEYS[member["rule"], member["version"]], entry["artifact_version"]]]
                    or job["manifest_sha256"] != sha256(manifest).hexdigest()):
                raise ValueError("构建结果、清单或文件摘要发生变化")
            files = json.loads((folder / entry["path"] / "shared/runtime.json").read_bytes())["files"]
            from app.cli.dependency_graph import rule_project_files
            expected_files = {name: sha256((runtime.ROOT / name).read_bytes()).hexdigest()
                              for name in rule_project_files(member["rule"])}
            actual_files = {k[8:]: v for k, v in files.items() if k.startswith("project/")}
            if actual_files != expected_files:
                raise ValueError("构建所用源码与当前规则依赖不一致")
            result.update(status="complete", root_sha256=job["root_sha256"], artifact_version=entry["artifact_version"])
        elif job["status"] == "failed":
            result.update(status="failed", error=job["error"], retry_id=job["retry_id"])
        result.update(pid=job["pid"], exit_code=job["exit_code"])
    except (ValueError, OSError, KeyError, TypeError, AttributeError, HTTPException) as exc:
        result["error"] = str(exc)
    if result["status"] == "unconfirmed":
        with _lock:
            if key in _active:
                result["status"] = "working"
            else:
                result.setdefault("error", "未取得可核实的终态，保留原任务供对账")
    return result


@router.get("/{batch_id}")
def detail(batch_id: UUID):
    key = str(batch_id)
    with database() as db:
        db.execute("BEGIN")
        batch = db.execute("SELECT * FROM batches WHERE id=?", (key,)).fetchone()
        if not batch:
            raise HTTPException(404, "批次不存在")
        members = [dict(r) for r in db.execute("SELECT * FROM members WHERE batch=? ORDER BY rule", (key,))]
        attempts = list(db.execute("SELECT * FROM attempts WHERE batch=? ORDER BY rowid", (key,)))
        denied = list(db.execute("SELECT * FROM denied WHERE batch=? ORDER BY rowid", (key,)))
    tool = official.hash_tool(runtime.read_bytes(official.official_root() / official.HASH_PATH))
    counts = dict.fromkeys(STATES, 0)
    for member in members:
        history = [verified_attempt(member, a, batch["release"], tool) for a in attempts if a["rule"] == member["rule"]]
        state = history[-1]["status"] if history else ("pending" if member["available"] else "unavailable")
        member.update(status=state, history=history)
        member["denied"] = [{"request_id": r["request"], "reason": r["reason"]} for r in denied if r["rule"] == member["rule"]]
        counts[state] += 1
    return {**dict(batch), "members": members, "counts": counts}


@dataclass(frozen=True)
class MemberBuild:
    rule_id: str
    rule_version: str
    request_id: UUID
    retry_of: UUID | None


@router.post("/{batch_id}/members/{rule}/attempts/{request_id}")
def execute(batch_id: UUID, rule: str, request_id: UUID):
    batch, key = str(batch_id), str(request_id)
    with database() as db:
        db.execute("BEGIN IMMEDIATE")
        member = db.execute("SELECT * FROM members WHERE batch=? AND rule=?", (batch, rule)).fetchone()
        if not member:
            raise HTTPException(404, "批次或规则不存在")
        if not member["available"]:
            db.execute("INSERT OR IGNORE INTO denied VALUES(?,?,?,?)",
                       (batch, rule, key, "本批创建时未登记该执行器"))
            db.commit()
            raise HTTPException(409, "本批创建时未登记该执行器")
        previous = db.execute("SELECT * FROM attempts WHERE job=?", (key,)).fetchone()
        if previous:
            if (previous["batch"], previous["rule"]) != (batch, rule):
                raise HTTPException(409, "请求键已属于其他成员")
            replay = True
        else:
            replay = False
            release = db.execute("SELECT release FROM batches WHERE id=?", (batch,)).fetchone()[0]
            if current_release() != release:
                raise HTTPException(409, "执行源码或配置已更新，请建立新批次")
            last = db.execute("SELECT job FROM attempts WHERE batch=? AND rule=? ORDER BY rowid DESC LIMIT 1",
                              (batch, rule)).fetchone()
            parent = None
            if last:
                parent = UUID(last["job"])
                try:
                    expected = builds.status(parent).get("retry_id")
                except HTTPException:
                    expected = None
            else:
                expected = member["first_job"]
            if key != expected:
                raise HTTPException(409, "仅可启动待办任务或重试已确认失败的最新尝试")
            db.execute("INSERT INTO attempts VALUES(?,?,?,?)", (key, batch, rule, str(parent) if parent else None))
    if not replay:
        with _lock:
            _active.add(key)
        try:
            builds.start_job(MemberBuild(rule, member["version"], request_id, parent))
        finally:
            with _lock:
                _active.discard(key)
    return detail(batch_id)

