"""CLI-2 integration of the manifest selector, frozen rule engine and output contract."""
from pathlib import Path
import sys

import pytest

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "backend"))
from app.cli import runtime
from app.cli.b001_extract import page_facts
from app.cli.build import build, load_build
from app.cli.infer import evaluate, tasks_from
from app.cli.official import sources
from app.protocol.io import dumps
from app.protocol.validation import validate_semantics


def test_fixed_tag_90mm_uses_both_built_versions(tmp_path):
    config = tmp_path / "config.json"
    config.write_bytes(b"{}")
    rules = tmp_path / "rules.jsonl"
    rules.write_bytes(sources()["01_规则包/基础规则版本.jsonl"])
    artifact = build(rules, config, tmp_path / "build")
    loaded = load_build(artifact.path, config=config, expected_root_sha256=artifact.root_sha256)
    versions = dict(loaded.artifact_versions)
    task, facts = runtime.threshold_sample("3.0", 90)
    for version, label in [("3.0", "pass"), ("3.1", "reject")]:
        task["rule_version"] = version
        row = evaluate(task, facts, versions, "synthetic-90").prediction
        validate_semantics("output", row, task=task, expected_artifact_version=versions[version])
        assert (row["execution_status"], row["label"], row["applicability"]) == ("completed", label, "applicable")
        if version == "3.1":
            assert row["reason_code"] == "tag_not_allowed_at_size"
    assert versions["3.0"] != versions["3.1"]


def test_ocr_field_positions_and_unreadable_value():
    material = dict(material_id="arbitrary", page_index=4, role="package_photos")
    ocr = dict(width=200, height=100, lines=[
        dict(text="型 号 : XR-8", words=[dict(rect=[10, 10, 60, 10])]),
        dict(text="材 料 编 号", words=[dict(rect=[10, 40, 40, 10])]),
        dict(text="QLAB ． 123456", words=[dict(rect=[70, 41, 60, 10])])])
    page, kind, label, raw = page_facts(material, ocr, {"source_type": "photo"})
    assert kind == "labels" and page["inspection"] == "incomplete"
    assert label["model"] == {"status": "value", "value": "XR-8"}
    assert label["material_number"] == {"status": "unreadable", "value": None}
    assert label["connection_visible"] is None and label["carrier"] == "unknown"
    assert label["field_sources"]["material_number"] == [
        dict(material_id="arbitrary", page_index=4, bbox=[.05, .4, .65, .51])]
    assert raw["material_number"][0]["text"] == "QLAB ． 123456"


def test_duplicate_units_refused():
    task, _ = runtime.threshold_sample("3.1", 90)
    with pytest.raises(runtime.BuildError, match="duplicate_input_unit"):
        tasks_from((dumps(task) + b"\n") * 2)


def test_unit_failure_does_not_hide_other_units(tmp_path):
    from app.cli.infer import execute_tasks
    from app.cli.runtime import sha
    inputs = tmp_path / "inputs"
    inputs.mkdir()
    outputs = tmp_path / "outputs"
    outputs.mkdir()
    bad, _ = runtime.threshold_sample("3.0", 90)
    bad["audit_unit_id"] = "missing-image"
    unsupported = dict(bad, audit_unit_id="unsupported", rule_version="9.9")
    good = dict(bad, audit_unit_id="known-version", materials=[])
    data = b"".join(dumps(t) + b"\n" for t in (bad, unsupported, good))
    source = inputs / "tasks.jsonl"
    source.write_bytes(data)
    records = execute_tasks(dict(input=str(source), input_sha256=sha(data), output_root=str(outputs)),
                            {"3.0": "synthetic-build-entry"})
    assert records[0]["prediction"]["error_code"] == "material_access_error"
    assert records[0]["prediction"]["label"] is None
    assert records[1]["failure"] == "no_executed_manifest_entry" and "prediction" not in records[1]
    assert records[2]["prediction"]["execution_status"] == "completed"
