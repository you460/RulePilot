from contextlib import ExitStack
import csv
import io
import json
import shutil
from pathlib import Path
import sys

import pytest

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "backend"))
from app.cli import build as module
from app.cli import official
from app.cli.runtime import BuildError


def test_complete_layout_and_limits(tmp_path):
    pairs = [("B001", "3.0"), ("B001", "3.1")]
    pairs.extend((f"R{index:03d}", "3.0") for index in range(1, 61))
    with pytest.raises(BuildError, match="artifact_resource_limit"):
        module._layout([*pairs, ("R061", "3.0")])
    files, dirs = layout = module._layout(pairs)
    assert (len(files), len(dirs)) == (499, 434)
    assert len(module._layout(pairs, committed=False)[0]) == 498
    candidate_files, candidate_dirs = module._layout(pairs, report=True)
    assert candidate_files == files | {"iteration_report.json"}
    assert candidate_dirs == dirs and len(candidate_files) == module.MAX_FILES == 500
    for name in files:
        path = tmp_path / name
        path.parent.mkdir(parents=True, exist_ok=True)
        path.touch()
    found, found_dirs = module._scan(tmp_path, layout=layout)
    assert (set(found), found_dirs) == layout
    tool = official.hash_tool(official.sources()[official.HASH_PATH])
    with ExitStack() as stack:
        guards = module.DirectoryLocks(stack)
        pinned = module._read_locked(found, stack, guards)
        assert module._check_files(tmp_path, pinned, tool) == tool.path_digest(tmp_path)
    (tmp_path / "extra").touch()
    with pytest.raises(BuildError, match="artifact_layout_mismatch"):
        module._scan(tmp_path, layout=layout)


def test_scan_byte_limit(tmp_path):
    info = tmp_path / "build_info.json"
    with info.open("wb") as stream:
        stream.truncate(module.MAX_ARTIFACT_BYTES)
    paths, _ = module._scan(tmp_path)
    assert paths == {"build_info.json": info}
    (tmp_path / "artifact_manifest.json").write_bytes(b"x")
    with pytest.raises(BuildError, match="artifact_resource_limit"):
        module._scan(tmp_path)


def test_scan_rejects_unregistered_tree(tmp_path):
    (tmp_path / "engine/R061/3.0/rules").mkdir(parents=True)
    with pytest.raises(BuildError, match="artifact_layout_mismatch"):
        module._scan(tmp_path)


def test_selected_manifest_rejects_surplus_registered_subtree(tmp_path):
    public = official.sources()
    tool = official.hash_tool(public[official.HASH_PATH])
    files, directories = module._layout([("B001", "3.0"), ("B001", "3.1")])
    for directory in directories:
        (tmp_path / directory).mkdir(parents=True, exist_ok=True)
    for name in files:
        (tmp_path / name).write_bytes(b"{}")
    entry = dict(rule_id="B001", rule_version="3.0", artifact_version="v",
                 path="engine/B001/3.0", sha256=tool.path_digest(tmp_path / "engine/B001/3.0"))
    (tmp_path / "artifact_manifest.json").write_bytes(tool.canonical({"entries": [entry]}))
    with pytest.raises(BuildError, match="artifact_layout_mismatch"):
        module.load_build(tmp_path, config=tmp_path / "unused", expected_root_sha256=tool.path_digest(tmp_path))


def test_partial_ledger_matches_official_template_and_entry(tmp_path):
    public = official.sources()
    tool = official.hash_tool(public[official.HASH_PATH])
    chosen = {"R060/3.0": module._canonical(public)["R060/3.0"]}
    config = tmp_path / "config.json"
    config.write_text("{}", encoding="utf8")
    files, versions = module._plan(chosen, module._config(config, public), {}, public, tool)
    template = official.official_root() / "02_协议与评分/60条建设台账模板.csv"
    with template.open(encoding="utf-8-sig", newline="") as stream:
        official_rows = csv.DictReader(stream)
        ledger = csv.DictReader(io.StringIO(files["ledger.csv"].decode("utf8")))
        assert ledger.fieldnames == official_rows.fieldnames
        rows = list(ledger)
        assert [(r["rule_id"], r["rule_version"]) for r in rows] == [
            (r["rule_id"], r["rule_version"]) for r in official_rows]
    assert all(r["build_status"]=="not_requested" and not any(r[k] for k in ledger.fieldnames[3:])
               for r in rows[:-1])
    row = rows[-1]
    assert row["build_status"] == "built" and row["artifact_version"] == versions["R060/3.0"]
    info = json.loads(files[row["trace_path"]])
    assert info["format"] == "rulepilot-cli1-v2"
    record = info["construction_records"]["R060"]
    prefix = record["path"] + "/"
    assert row["artifact_sha256"] == record["sha256"] == tool.digest_obj({
        n.removeprefix(prefix):tool.digest_bytes(b) for n,b in files.items() if n.startswith(prefix)})
    assert record["entry_point"] == json.loads(files[prefix+"engine/executor.json"])["entry_point"]
    assert all(row[k] == "" for k in ("accuracy","build_seconds","manual_edit_count","machine_review_rate"))


@pytest.fixture(scope="module")
def single_advanced_build(tmp_path_factory):
    root = tmp_path_factory.mktemp("ledger")
    public = official.sources()
    row = module._canonical(public)["R060/3.0"]
    rules = root/"rules.jsonl"
    rules.write_text(json.dumps(row, ensure_ascii=False)+"\n", encoding="utf8")
    config = root/"config.json"
    config.write_bytes(b"{}")
    module.build(rules, config, root/"base")
    return root, official.hash_tool(public[official.HASH_PATH])


@pytest.mark.parametrize(("kind","error"), [
    ("missing", "artifact_layout_mismatch"), ("altered", "artifact_content_mismatch"),
    ("false_record", "artifact_content_mismatch"), ("extra", "artifact_layout_mismatch"),
    ("legacy_marker", "legacy_build_requires_original_runtime"),
])
def test_rehashed_ledger_or_construction_damage_fails(single_advanced_build, tmp_path, kind, error):
    original, tool = single_advanced_build
    root = tmp_path/"damaged"
    shutil.copytree(original/"base", root)
    ledger, info = root/"ledger.csv", root/"build_info.json"
    if kind in {"missing", "legacy_marker"}:
        ledger.unlink()
    if kind == "altered":
        ledger.write_bytes(ledger.read_bytes().replace(b",built,", b",failed,"))
    if kind in {"false_record", "legacy_marker"}:
        metadata = json.loads(info.read_bytes())
        if kind == "legacy_marker":
            metadata["format"] = "rulepilot-cli1-v1"
            del metadata["construction_records"]
        else:
            metadata["construction_records"]["R060"]["entry_point"] = "wrong"
        info.write_text(json.dumps(metadata), encoding="utf8")
    if kind == "extra":
        (root/"another.csv").write_bytes(b"")
    with pytest.raises(BuildError, match=error):
        module.load_build(root, config=original/"config.json", expected_root_sha256=tool.path_digest(root))
