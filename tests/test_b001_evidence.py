"""Image-to-CLI controls. No manual facts enter these tasks."""
import json
import os
from pathlib import Path
import shutil
import subprocess
import sys

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "backend"))
from app.cli.official import official_root
from app.protocol.validation import validate_semantics


def cli(*args, receipt=None):
    env = os.environ.copy()
    if receipt:
        env["RULEPILOT_BUILD_RECEIPT"] = str(receipt)
    result = subprocess.run([sys.executable, "-B", "-m", "app.cli", *map(str, args)],
                            cwd=ROOT / "backend", env=env, capture_output=True, check=True)
    return json.loads(result.stdout)


def image_controls(directory):
    directory = directory.resolve()
    inputs = directory / "controls/inputs"
    outputs = directory / "controls/outputs"
    trust = directory / "trust"
    for folder in (inputs, outputs, trust):
        folder.mkdir(parents=True, exist_ok=True)
    subprocess.run([shutil.which("pwsh"), "-NoProfile", "-File", str(Path(__file__).with_name("b001_evidence_images.ps1")),
                    "-Directory", str(inputs)], check=True)
    cases = {"different": ["different"], "same": ["same"], "superseded": ["old","same"],
             "uncertain": ["uncertain"], "printed-dot": ["dot"], "printed-space": ["space"]}
    tasks = []
    for unit, proofs in cases.items():
        materials = []
        for name in ["package", *proofs]:
            # One pair deliberately has reversed role hints. Page pixels determine its kind.
            package_hint = (name == "package") != (unit == "same")
            materials.append(dict(material_id=name, page_index=1, relative_path=name+".png",
                                  media_type="image/png", role="package_photos" if package_hint else "certificate_pages"))
        tasks.append(dict(audit_unit_id=unit, sample_id="offline-"+unit, rule_id="B001", rule_version="3.1",
                          review_date="2028-01-01", materials=materials,
                          metadata=dict(market="Q", category="桌面灯", power_mode="可充电", declared_model="XR482",
                                        package_longest_edge_mm=160,
                                        material_context={m["material_id"]: {"source_type":"photo"} for m in materials})))
    source = inputs / "tasks.jsonl"
    source.write_text("".join(json.dumps(t)+"\n" for t in tasks), "utf8")
    config = trust / "config.json"
    config.write_text("{}", "utf8")
    artifact = directory / "build"
    receipt = trust / "build.json"
    build = cli("build", "--rules", official_root()/"01_规则包/基础规则版本.jsonl",
                "--config", config, "--out", artifact)
    receipt.write_text(json.dumps(build), "utf8")
    predictions = outputs / "predictions.jsonl"
    run = cli("infer","--input",source,"--artifacts",artifact,"--out",predictions,receipt=receipt)
    trace = json.loads(Path(run["trace"]).read_bytes())
    rows = [json.loads(line) for line in predictions.read_bytes().splitlines()]
    expected = {"different": ("reject","cross_material_number_mismatch"), "same": ("ambiguous","label_carrier"),
                "superseded": ("ambiguous","label_carrier"), "uncertain": ("ambiguous","void_state_unknown"),
                "printed-dot": ("reject","certificate_number_format"), "printed-space": ("ambiguous","inspection_incomplete")}
    version = dict(build["artifact_versions"])["3.1"]
    for t, row, rec in zip(tasks, rows, trace["records"], strict=True):
        validate_semantics("output", row, task=t, expected_artifact_version=version)
        assert (row["label"], row["reason_code"]) == expected[t["audit_unit_id"]], (t["audit_unit_id"],row["reason"])
        assert row["trace_id"] == rec["trace_id"]
        for obs in rec["observations"]:
            inspected = obs["record_inspection"]
            assert inspected["frame_bbox"] and inspected["readings"]["material_number"]
            if obs["material"]["material_id"] != "space":
                assert inspected["readings"]["material_number"]["separators"]
            name = obs["material"]["material_id"]
            assert inspected["voided"] == {"old":"yes","uncertain":"unknown"}.get(name,"no")
            assert inspected["kind"] == ("package" if name=="package" else "certificate")
        if t["audit_unit_id"] in ("same","superseded","uncertain"):
            assert all(f["code"]!="cross_material_number_mismatch" for f in rec["diagnostic"]["findings"])
        if t["audit_unit_id"]=="printed-space":
            assert rec["facts"]["certificates"][0]["material_number"] == {"status":"unreadable","value":None}
        if t["audit_unit_id"]=="printed-dot":
            assert rec["facts"]["certificates"][0]["material_number"]["value"] == "QLAB.582346"


def test_image_controls(tmp_path):
    image_controls(tmp_path)


if __name__ == "__main__":
    image_controls(Path(sys.argv[1]))
