"""Run isolated single-rule build/load and image controls; retain predictions and traces."""
import json
from pathlib import Path
import shutil
import subprocess
import sys

from test_b001_evidence import cli, official_root, validate_semantics


CASES = {
    "R019": [
        ("front-value-hidden", ["front"], "pass"),
        ("nested-model-label", ["front-label"], "pass"),
        ("empty-front", ["front-empty"], "reject"),
        ("back-only", ["back"], "ambiguous"),
        ("only-on-back", ["front-empty", "back"], "reject"),
        ("covered-front", ["front-covered", "back"], "ambiguous"),
        ("wrong-designation", ["front"], "ambiguous"),
        ("both-surfaces-one-page", ["front-and-back"], "reject"),
    ],
    "R020": [
        ("body-value-hidden", ["body"], "pass"),
        ("body-and-paper", ["paper", "body"], "pass"),
        ("only-on-paper", ["body-empty", "paper"], "reject"),
        ("only-on-package", ["body-empty", "package-serial"], "reject"),
        ("empty-body", ["body-empty"], "reject"),
        ("no-body-view", ["paper"], "ambiguous"),
        ("unknown-carrier", ["unknown"], "ambiguous"),
        ("plate-without-fasteners", ["unfixed"], "ambiguous"),
        ("body-fixed-plate", ["fixed"], "pass"),
    ],
}


def run(root):
    root.mkdir(parents=True)
    images = root / "inputs"
    images.mkdir()
    subprocess.run([shutil.which("pwsh"), "-NoProfile", "-File", Path(__file__).with_name("f04_faces_images.ps1"),
                    "-Directory", images], check=True)
    rules = (official_root() / "01_规则包/进阶规则60条.jsonl").read_bytes().splitlines()
    results = []
    for rule, cases in CASES.items():
        run_dir = root / rule
        trust = run_dir / "trust"
        trust.mkdir(parents=True)
        out = run_dir / "out"
        out.mkdir()
        source = trust / "rules.jsonl"
        source.write_bytes(next(b for b in rules if json.loads(b)["rule_id"] == rule) + b"\n")
        config = trust / "config.json"
        config.write_text("{}", "utf8")
        artifact = run_dir / "build"
        built = cli("build", "--rules", source, "--config", config, "--out", artifact)
        receipt = trust / "build.json"
        receipt.write_text(json.dumps(built), "utf8")
        loaded = cli("load", "--artifacts", artifact, "--config", config, "--root-sha256", built["root_sha256"],
                     "--rule-id", rule, "--rule-version", "3.0")
        (trust / "load.json").write_text(json.dumps(loaded), "utf8")
        assert loaded["executor_id"] == f"rulepilot.{rule.lower()}.3.0"
        tasks = []
        for name, scenes, expected in cases:
            materials, context = [], {}
            for i, scene in enumerate(scenes):
                ident = f"m{i}"
                role = ("package_photos" if rule == "R019" or scene == "package-serial" else
                        "instruction_photos" if scene == "paper" else "product_photos")
                materials.append(dict(material_id=ident, page_index=1, role=role,
                                      relative_path=scene+".png", media_type="image/png"))
                if rule == "R019":
                    context[ident] = {"face_id": "back" if name == "wrong-designation" or scene == "back" else "front"}
            tasks.append(dict(audit_unit_id=name, sample_id=name, rule_id=rule, rule_version="3.0",
                              review_date="2026-12-05", materials=materials, metadata={"material_context":context}))
        src = images / (rule+".jsonl")
        src.write_text("".join(json.dumps(t)+"\n" for t in tasks), "utf8")
        pred = out / "predictions.jsonl"
        summary = cli("infer", "--input", src, "--artifacts", artifact, "--out", pred, receipt=receipt)
        trace = json.loads(Path(summary["trace"]).read_bytes())
        assert summary["errors"] == summary["missing"] == 0 and trace["root_sha256"] == built["root_sha256"]
        assert {"app.cli.f04_faces", "app.rules.f04_faces", "app.rules."+rule.lower()} <= trace["loaded_modules"].keys()
        for task, row, record, (name, scenes, expected) in zip(tasks, map(json.loads, pred.read_bytes().splitlines()),
                                                               trace["records"], cases, strict=True):
            validate_semantics("output", row, task=task, expected_artifact_version=loaded["artifact_version"])
            assert row["trace_id"] == record["trace_id"] and row["execution_status"] == "completed"
            assert row["applicability"] == "applicable" and row["evidence"]
            if expected == "reject":
                assert row["reason_code"] == ("mark_missing" if name.startswith("empty") else "mark_elsewhere_only")
            if expected == "pass":
                assert any("字段名称" in e["fact"] and "bbox" in e for e in row["evidence"])
            if name == "body-fixed-plate":
                assert sum("铆钉" in e["fact"] for e in row["evidence"]) == 2
            results.append(dict(rule=rule, case=name, scenes=scenes, expected=expected, actual=row["label"],
                                reason=row["reason_code"], trace_id=row["trace_id"]))
    (root/"results.json").write_text(json.dumps(results, indent=2), "utf8")
    assert all(r["expected"] == r["actual"] for r in results), [r for r in results if r["actual"] != r["expected"]]


def test_f04_faces(tmp_path):
    run(tmp_path/"faces")


if __name__ == "__main__":
    run(Path(sys.argv[1]).resolve())
