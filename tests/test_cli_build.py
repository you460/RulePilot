"""CLI-1 tests: public rules, synthetic readiness probes, temporary artifacts only."""
import copy
from dataclasses import asdict
import json
from pathlib import Path
import shutil
import subprocess
import sys
from unittest.mock import patch

import pytest

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "backend"))
from app.cli import build as module
from app.cli import official, runtime
from app.cli.__main__ import main
from app.cli.build import build, load_build
from app.cli.runtime import BuildError

@pytest.fixture(scope="module")
def inputs(tmp_path_factory):
    p = tmp_path_factory.mktemp("cli1-input")
    public = official.sources()
    records = [json.loads(line) for line in public["01_规则包/基础规则版本.jsonl"].splitlines()]
    rules = p / "rules.jsonl"
    rules.write_bytes(public["01_规则包/基础规则版本.jsonl"])
    config = p / "config.json"
    config.write_text("{}", encoding="utf-8")
    return p, rules, config, records

@pytest.fixture(scope="module")
def built(inputs, tmp_path_factory):
    _, rules, config, _ = inputs
    output = tmp_path_factory.mktemp("cli1-build-parent") / "baseline"
    result = build(rules, config, output)
    return output, result

def write_rows(path, rows):
    path.write_text("".join(json.dumps(r, ensure_ascii=False)+"\n" for r in rows), encoding="utf-8")

def test_dual_build_and_actual_verified_imports(built, inputs):
    out, result = built
    assert result.reused is False
    assert set(dict(result.artifact_versions)) == {"3.0", "3.1"}
    assert len(set(dict(result.artifact_versions).values())) == 2
    loaded = load_build(out, config=inputs[2], expected_root_sha256=result.root_sha256)
    assert loaded.runtime_verified
    assert loaded.executor_id("3.0") == "rulepilot.b001.3.0"
    assert loaded.executor_id("3.1") == "rulepilot.b001.3.1"
    with pytest.raises(BuildError, match="version_not_in_build"):
        loaded.executor_id("4.0")
    manifest = json.loads((out / "artifact_manifest.json").read_bytes())
    assert all(set(e) == {"rule_id", "rule_version", "artifact_version", "path", "sha256"}
               for e in manifest["entries"])

@pytest.mark.parametrize("index", [0, 1])
def test_single_version_and_wrong_selection(inputs, tmp_path, index):
    rules = tmp_path / "single.jsonl"
    write_rows(rules, [inputs[3][index]])
    result = build(rules, inputs[2], tmp_path / "out")
    version = inputs[3][index]["version"]
    assert [v for v, av in result.artifact_versions] == [version]
    with pytest.raises(BuildError, match="version_not_in_build"):
        load_build(result.path, config=inputs[2], expected_root_sha256=result.root_sha256,
                   version="3.1" if version == "3.0" else "3.0")

def test_repeat_build_does_not_write(built, inputs):
    out, previous = built
    before = {p.relative_to(out).as_posix(): (p.read_bytes(), p.stat().st_mtime_ns)
              for p in out.rglob("*") if p.is_file()}
    again = build(inputs[1], inputs[2], out)
    assert again.reused and again.root_sha256 == previous.root_sha256
    assert before == {p.relative_to(out).as_posix(): (p.read_bytes(), p.stat().st_mtime_ns)
                      for p in out.rglob("*") if p.is_file()}

def test_identical_duplicate_import_is_idempotent(inputs, tmp_path, built):
    rules = tmp_path / "duplicate.jsonl"
    write_rows(rules, [inputs[3][0], inputs[3][1], inputs[3][0]])
    result = build(rules, inputs[2], tmp_path / "out")
    assert result.root_sha256 == built[1].root_sha256

@pytest.mark.parametrize("case", ["different_body", "unsupported_version", "wrong_rule", "empty", "invalid_json", "duplicate_key"])
def test_input_failures_before_output(inputs, tmp_path, case):
    rows = copy.deepcopy(inputs[3])
    p = tmp_path / "bad.jsonl"
    if case == "different_body":
        altered = dict(rows[0], rule_text="changed")
        rows.append(altered)
    elif case == "unsupported_version":
        rows[0]["version"] = "4.0"
    elif case == "wrong_rule":
        rows[0]["rule_id"] = "R001"
    elif case == "empty":
        rows = []
    write_rows(p, rows)
    if case == "invalid_json":
        p.write_text("{broken\n", encoding="utf-8")
    elif case == "duplicate_key":
        p.write_text('{"version":"3.0","version":"3.1"}\n', encoding="utf-8")
    with pytest.raises(ValueError):
        build(p, inputs[2], tmp_path / "out")
    assert not (tmp_path / "out").exists()

@pytest.mark.parametrize("value", [{"model": "not-supported"}, {"general": "modified"},
                                  {"supplement": "modified"}, {"build_label": 1}, []])
def test_config_rejects_unsupported_values(inputs, tmp_path, value):
    p = tmp_path / "config.json"
    p.write_text(json.dumps(value), encoding="utf-8")
    with pytest.raises(BuildError):
        build(inputs[1], p, tmp_path / "out")
    assert not (tmp_path / "out").exists()

def test_changed_config_rejects_old_artifact(built, tmp_path):
    config = tmp_path / "config.json"
    config.write_text('{"build_label":"different-release"}', encoding="utf-8")
    with pytest.raises(BuildError, match="artifact_content_mismatch"):
        load_build(built[0], config=config, expected_root_sha256=built[1].root_sha256)

@pytest.mark.parametrize("name", [
    "engine/B001/3.0/rules/record.json", "engine/B001/3.0/sop/sop.json",
    "engine/B001/3.0/policy/policy.json", "engine/B001/3.0/engine/executor.json",
    "engine/B001/3.0/shared/runtime.json", "engine/B001/3.0/policy/config.json",
    "build_info.json", "artifact_manifest.json",
])
def test_tampering_rejects_with_external_root_pin(built, inputs, tmp_path, name):
    out = tmp_path / "tampered"
    shutil.copytree(built[0], out)
    target = out / name
    target.write_bytes(target.read_bytes() + b" ")
    with pytest.raises(BuildError, match="root_digest_mismatch"):
        load_build(out, config=inputs[2], expected_root_sha256=built[1].root_sha256)

def test_manifest_self_reference_and_extra_fields_reject_even_with_recomputed_root(built, inputs, tmp_path):
    out = tmp_path / "tampered"
    shutil.copytree(built[0], out)
    p = out / "artifact_manifest.json"
    obj = json.loads(p.read_bytes())
    obj["entries"][0]["path"] = "."
    p.write_text(json.dumps(obj), encoding="utf-8")
    tool = official.hash_tool(official.sources()[official.HASH_PATH])
    with pytest.raises(BuildError, match="manifest_path_or_duplicate"):
        load_build(out, config=inputs[2], expected_root_sha256=tool.path_digest(out))

@pytest.mark.parametrize("kind", ["missing_manifest", "extra_file", "empty_directory", "missing_entry"])
def test_abnormal_layout(built, inputs, tmp_path, kind):
    out = tmp_path / "broken"
    shutil.copytree(built[0], out)
    if kind == "missing_manifest":
        (out / "artifact_manifest.json").unlink()
    elif kind == "extra_file":
        (out / ".unexpected").write_text("x", encoding="utf-8")
    elif kind == "empty_directory":
        (out / "unexpected").mkdir()
    else:
        (out / "engine/B001/3.1/rules/record.json").unlink()
    with pytest.raises(BuildError):
        load_build(out, config=inputs[2], expected_root_sha256=built[1].root_sha256)

def test_unknown_existing_directory_never_overwritten(inputs, tmp_path):
    out = tmp_path / "existing"
    out.mkdir()
    marker = out / "user.txt"
    marker.write_text("preserve", encoding="utf-8")
    with pytest.raises(BuildError, match="existing_output_refused"):
        build(inputs[1], inputs[2], out)
    assert list(out.iterdir()) == [marker]
    assert marker.read_text(encoding="utf-8") == "preserve"

def test_partial_failure_retained_and_unloadable(inputs, tmp_path, monkeypatch):
    out = tmp_path / "partial"
    actual = module._new_file
    count = 0
    def failing(path, data):
        nonlocal count
        count += 1
        if count == 3:
            raise OSError("synthetic disk full")
        actual(path, data)
    monkeypatch.setattr(module, "_new_file", failing)
    with pytest.raises(BuildError, match="build_failed_partial_retained"):
        build(inputs[1], inputs[2], out)
    assert out.exists()
    assert not (out / "artifact_manifest.json").exists()
    with pytest.raises(BuildError, match="incomplete_build"):
        load_build(out, config=inputs[2], expected_root_sha256="0"*64)

def test_official_hash_fixture_and_wrong_tool_rejected():
    public = official.sources()
    tool = official.hash_tool(public[official.HASH_PATH])
    root = official.official_root() / "02_协议与评分"
    expected = json.loads((root / "hash_fixture_expected.json").read_bytes())
    assert tool.tree_digest(root / "hash_fixture") == expected["tree_sha256"]
    with pytest.raises(BuildError, match="official_hash_tool_changed"):
        official.hash_tool(public[official.HASH_PATH] + b"\n")

def test_no_root_pin_no_load(built, inputs):
    with pytest.raises(BuildError, match="trusted_root_digest_required"):
        load_build(built[0], config=inputs[2], expected_root_sha256=None)

def test_dependency_drift_fault_injection(built, inputs, tmp_path, monkeypatch):
    # An installed dependency is NOT modified. Swap one inventoried payload with a temporary changed copy.
    original = runtime.runtime_files
    paths, versions = original()
    key = next(k for k in paths if k.startswith("dependency/pydantic/") and k.endswith(".py"))
    changed = tmp_path / "changed_dependency.py"
    changed.write_bytes(paths[key].read_bytes() + b"\n# simulated installation drift\n")
    paths[key] = changed
    # Fingerprint drift injection at the verifier boundary; installed libraries are untouched.
    def verify(expected, artifacts):
        with patch.object(runtime, "runtime_files", return_value=(paths, versions)):
            actual, _ = runtime.capture_runtime()
        if actual != expected:
            raise BuildError("runtime_binding_mismatch")
        raise AssertionError("changed dependency was not detected")
    monkeypatch.setattr(module, "verify_runtime", verify)
    with pytest.raises(BuildError, match="runtime_binding_mismatch"):
        load_build(built[0], config=inputs[2], expected_root_sha256=built[1].root_sha256)

def _copied_runtime(tmp_path):
    copied = tmp_path / "runtime-copy"
    for rel in runtime.PROJECT_FILES:
        dst = copied / rel
        dst.parent.mkdir(parents=True, exist_ok=True)
        shutil.copyfile(ROOT / rel, dst)
    return copied

def test_actual_executor_file_change_in_isolated_copy(built, inputs, tmp_path):
    copied = _copied_runtime(tmp_path)
    target = copied / "backend/app/rules/b001.py"
    target.write_bytes(target.read_bytes() + b"\n# isolated test mutation\n")
    code = ("import sys;sys.path.insert(0,sys.argv[1]);"
            "from app.cli.build import load_build;"
            "load_build(sys.argv[2],config=sys.argv[3],expected_root_sha256=sys.argv[4])")
    p = subprocess.run([sys.executable, "-I", "-B", "-c", code, str(copied / "backend"),
                        str(built[0]), str(inputs[2]), built[1].root_sha256],
                       capture_output=True, timeout=90)
    assert p.returncode != 0
    assert b"runtime_probe_failed" in p.stderr

def test_fresh_probe_does_not_reuse_parent_monkeypatch(built):
    from app.rules import b001
    descriptor = json.loads((built[0] / "engine/B001/3.0/shared/runtime.json").read_bytes())
    with patch.object(b001, "evaluate_b001", side_effect=AssertionError("stale parent module")):
        answer = runtime.verify_runtime(descriptor, dict(built[1].artifact_versions))
    assert len(answer["verified"]) == 2
    assert answer["loaded_modules"]["app.rules.b001"] == descriptor["files"]["project/backend/app/rules/b001.py"]
    assert answer["probe_only"] is True

def test_iterate_requires_four_arguments():
    with pytest.raises(SystemExit) as exc:
        main(["iterate", "--input", "unused.jsonl"])
    assert exc.value.code == 2

def test_cli_requires_arguments():
    with pytest.raises(SystemExit) as exc:
        main(["build"])
    assert exc.value.code == 2

def test_cli_real_build_in_fresh_process(inputs, tmp_path):
    code = """import sys, runpy
def guard(event, args):
    if event in ("socket.connect", "socket.getaddrinfo", "sqlite3.connect"):
        raise AssertionError(event)
sys.addaudithook(guard)
sys.path.insert(0, sys.argv.pop(1))
runpy.run_module("app.cli", run_name="__main__")
"""
    p = subprocess.run([sys.executable, "-I", "-B", "-c", code, str(ROOT / "backend"), "build",
                        "--rules", str(inputs[1]), "--config", str(inputs[2]), "--out", str(tmp_path / "out")],
                       capture_output=True, timeout=120)
    assert p.returncode == 0, p.stderr.decode("utf-8", errors="replace")
    result = json.loads(p.stdout)
    assert result["status"] == "complete"
    assert len(result["artifact_versions"]) == 2

def test_unlisted_dependency_resources_rejected(tmp_path):
    from types import SimpleNamespace
    from pathlib import PurePosixPath
    package = tmp_path / "package"
    package.mkdir()
    (package / "known.json").write_text("{}", encoding="utf-8")
    distribution = SimpleNamespace(files=[PurePosixPath("package/known.json")],
                                   locate_file=lambda name: tmp_path / str(name))
    assert set(runtime.distribution_payload(distribution)) == {"package/known.json"}
    (package / "unexpected.json").write_text("{}", encoding="utf-8")
    with pytest.raises(BuildError, match="dependency_file_collection_changed"):
        runtime.distribution_payload(distribution)

def test_preloaded_dependency_rejected_in_fresh_child():
    code = """import sys,types
from pathlib import Path
p=Path(sys.argv[1]); m=types.ModuleType('probe_test'); m.__file__=str(p)
sys.modules[m.__name__]=m; exec(compile(p.read_bytes(),str(p),'exec'),m.__dict__)
foreign=types.ModuleType('fake_preloaded_dependency')
foreign.__file__='C:/synthetic/site-packages/fake.py'
sys.modules[foreign.__name__]=foreign
m.probe({})
"""
    p = subprocess.run([sys.executable, "-I", "-B", "-c", code, str(Path(runtime.__file__))],
                       capture_output=True, timeout=30)
    assert p.returncode != 0
    assert b"preloaded_dependency_forbidden" in p.stderr

@pytest.mark.parametrize("key, bad, code", [
    ("rule_id", "R061", "invalid_manifest_entry"),
    ("rule_version", "9.0", "invalid_manifest_entry"),
    ("artifact_version", "wrong-artifact", "artifact_content_mismatch"),
])
def test_invalid_manifest_identity_even_with_new_root(built, inputs, tmp_path, key, bad, code):
    root = tmp_path / "changed"
    shutil.copytree(built[0], root)
    manifest = root / "artifact_manifest.json"
    obj = json.loads(manifest.read_bytes())
    obj["entries"][0][key] = bad
    tool = official.hash_tool(official.sources()[official.HASH_PATH])
    manifest.write_bytes(tool.canonical(obj) + b"\n")
    with pytest.raises(BuildError, match=code):
        load_build(root, config=inputs[2], expected_root_sha256=tool.path_digest(root))


def test_cli_load_matches_both_registered_thresholds(built, inputs, capsys):
    out, receipt = built
    args = ["load", "--artifacts", str(out), "--config", str(inputs[2]),
            "--root-sha256", receipt.root_sha256, "--rule-id", "B001", "--rule-version"]
    for version, threshold in (("3.0", 100), ("3.1", 80)):
        assert main(args + [version]) == 0
        result = json.loads(capsys.readouterr().out)
        assert result["artifact_version"] == dict(receipt.artifact_versions)[version]
        desc = json.loads((out / "engine/B001" / version / "engine/executor.json").read_bytes())
        assert desc["threshold_mm"] == threshold
        assert desc["executor_id"] == result["executor_id"]
    with pytest.raises(BuildError, match="unsupported_rule_or_version"):
        load_build(out, config=inputs[2], expected_root_sha256=receipt.root_sha256,
                   rule_id="R061", version="3.0")
    with pytest.raises(BuildError, match="version_not_in_build"):
        load_build(out, config=inputs[2], expected_root_sha256=receipt.root_sha256,
                   rule_id="R001", version="3.0")
