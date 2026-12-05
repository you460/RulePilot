"""Run directly with an unused output directory to retain the synthetic first run."""
import hashlib
import json
import os
from pathlib import Path
import shutil
import subprocess
import sys
from uuid import uuid4

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "backend"))
from app.cli.official import RULE_FILES, official_root
from app.protocol.validation import validate_semantics


def write_lines(path, rows):
    path.write_text("".join(json.dumps(row, ensure_ascii=False) + "\n" for row in rows), "utf8")


def first_run(directory):
    directory.mkdir(parents=True)
    inputs = directory / "inputs"
    out = directory / "out"
    trust = directory / "trust"
    for folder in (inputs, out, trust):
        folder.mkdir()
    config = trust / "config.json"
    config.write_text("{}", "utf8")
    commands = directory / "commands.jsonl"

    def run(args, *, receipt=None, expected=0):
        env = dict(os.environ, PYTHONDONTWRITEBYTECODE="1")
        if receipt:
            env["RULEPILOT_BUILD_RECEIPT"] = str(receipt)
        with commands.open("a", encoding="utf8") as stream:
            stream.write(json.dumps(dict(argv=list(map(str, args)), cwd=str(ROOT / "backend"),
                                         receipt=str(receipt) if receipt else None)) + "\n")
        p = subprocess.run(list(map(str, args)), cwd=ROOT/"backend", env=env, capture_output=True)
        assert p.returncode == expected, (p.stdout, p.stderr)
        return p.stdout

    def cli(*args, **kwargs):
        return json.loads(run([sys.executable, "-B", "-m", "app.cli", *args], **kwargs))

    run([shutil.which("pwsh"), "-NoProfile", "-File", Path(__file__).with_name("r007_images.ps1"),
         "-Directory", inputs])
    files = {}
    for name in ("clear", "covered", "blank", "unlocated"):
        filename = uuid4().hex + ".png"
        (inputs / (name+".png")).rename(inputs / filename)
        files[name] = filename

    specs = [("clear", "ｘｒ－４０２", "pass", "models_match"),
             ("clear", "XR4O2", "reject", "package_model_mismatch"),
             ("covered", "XR402", "ambiguous", "target_not_fully_readable"),
             ("blank", "XR402", "reject", "package_model_absent"),
             ("unlocated", "XR402", "ambiguous", "target_not_fully_readable")]
    tasks = []
    for name, declared, _, _ in specs:
        material = dict(material_id=uuid4().hex, relative_path=files[name], media_type="image/png",
                        role="package_photos", page_index=1)
        tasks.append(dict(audit_unit_id=uuid4().hex, sample_id=uuid4().hex, rule_id="R007",
                          rule_version="3.0", review_date="2026-12-04",
                          metadata={"declared_model": declared}, materials=[material]))
    source = inputs / "tasks.jsonl"
    write_lines(source, tasks)
    canon = {}
    for rule, path in RULE_FILES.items():
        rows = (official_root()/path).read_text("utf8").splitlines()
        canon[rule] = next(json.loads(line) for line in rows if
                           (json.loads(line)["rule_id"], json.loads(line)["version"]) == (rule, "3.0"))

    def build(name, rules):
        rule_file = trust / (name + ".jsonl")
        write_lines(rule_file, rules)
        artifact = directory / name
        result = cli("build", "--rules", rule_file, "--config", config, "--out", artifact)
        receipt = trust / (name + ".json")
        receipt.write_text(json.dumps(result), "utf8")
        return artifact, receipt, result

    artifact, receipt, result = build("r007", [canon["R007"]])
    manifest = json.loads((artifact/"artifact_manifest.json").read_bytes())["entries"]
    entry, = manifest
    assert (entry["rule_id"], entry["rule_version"]) == ("R007", "3.0")
    av = entry["artifact_version"]
    predictions = out / "predictions.jsonl"
    def batch(src, artifact, receipt, predictions, status=0):
        summary = cli("infer", "--input", src, "--artifacts", artifact, "--out", predictions,
                      receipt=receipt, expected=status)
        trace = json.loads(Path(summary["trace"]).read_bytes())
        return [json.loads(line) for line in predictions.read_bytes().splitlines()], trace

    rows, trace = batch(source, artifact, receipt, predictions)
    assert trace["root_sha256"] == result["root_sha256"]
    assert {"app.cli.r007","app.rules.advanced_f02"} <= trace["loaded_modules"].keys()
    assert trace["verified"][0]["executor_id"] == "rulepilot.r007.3.0"
    for task, row, record, spec in zip(tasks, rows, trace["records"], specs, strict=True):
        validate_semantics("output", row, task=task, expected_artifact_version=av)
        assert (row["label"], row["reason_code"]) == spec[2:]
        fact, = record["facts"]
        image, = task["materials"]
        log, = record["observations"]
        assert hashlib.sha256((inputs/image["relative_path"]).read_bytes()).hexdigest() == log["sha256"]
        assert row["trace_id"] == record["trace_id"] and fact["source"]["material_id"] == image["material_id"]
        assert fact["source"]["bbox"] == row["evidence"][0]["bbox"] and log["ocr"]["lines"]
        if spec[0] == "clear":
            assert fact["models"] == ["XR402"]
        if spec[0] == "covered":
            assert fact["visibility"] == "unreadable" and log["basis"] == "opaque_patch_after_field"

    error_task = dict(tasks[0], materials=[dict(tasks[0]["materials"][0],relative_path="unavailable.png")])
    error_file = inputs / "access-error.jsonl"
    write_lines(error_file, [error_task])
    failures, _ = batch(error_file, artifact, receipt, out/"error.jsonl", 1)
    failed, = failures
    assert (failed["execution_status"],failed["error_code"],failed["label"]) == ("error","material_access_error",None)

    mixed, mixed_receipt, mixed_result = build("mixed", list(canon.values()))
    selector = {}
    for rule in canon:
        selection = cli("load", "--artifacts", mixed, "--config", config,
                        "--root-sha256", mixed_result["root_sha256"], "--rule-id", rule, "--rule-version", "3.0")
        assert selection["executor_id"] == f"rulepilot.{rule.lower()}.3.0"
        selector[rule] = selection
    assert selector["B001"]["artifact_version"] != selector["R007"]["artifact_version"]
    assert selector["R007"]["artifact_version"] == av
    btask = dict(tasks[0], audit_unit_id=uuid4().hex, rule_id="B001",
                 metadata={"market":"outside-Q"}, materials=[])
    mixed_input = inputs / "mixed.jsonl"
    write_lines(mixed_input, [btask, tasks[0]])
    both, _ = batch(mixed_input, mixed, mixed_receipt, out/"mixed.jsonl")
    assert [(r["rule_id"],r["reason_code"],r["artifact_version"]) for r in both] == [
        ("B001","rule_not_applicable",selector["B001"]["artifact_version"]), ("R007","models_match",av)]
    missing, _ = batch(mixed_input, artifact, receipt, out/"r007-only.jsonl", 1)
    assert [r["rule_id"] for r in missing] == ["R007"]
    (directory/"selection.json").write_text(json.dumps(selector, indent=2), "utf8")


def test_r007_verified_first_run(tmp_path):
    first_run(tmp_path / "release")


if __name__ == "__main__":
    first_run(Path(sys.argv[1]).resolve())
