"""Image-to-infer controls for outlined labels on independently visible package surfaces."""
import json
from pathlib import Path
import shutil
import subprocess

from test_b001_carrier import make_scene_task, run_batch, write_tasks
from test_b001_evidence import cli, official_root


EXPECTED = {"adhesive": "outer_package", "printed": "outer_package", "off-surface": "unknown",
            "page-border": "unknown", "edge-covered": "unknown"}


def prepare(directory):
    inputs = directory / "inputs"
    inputs.mkdir(parents=True)
    scripts = Path(__file__).resolve().parent
    for script in ("b001_evidence_images.ps1", "b001_surface_images.ps1"):
        subprocess.run([shutil.which("pwsh"), "-NoProfile", "-File", str(scripts/script),
                        "-Directory", str(inputs)], check=True)
    shutil.copyfile(inputs/"same.png", inputs/"proof.png")
    tasks = [make_scene_task(name) for name in EXPECTED]
    for task in tasks:
        task["metadata"]["package_longest_edge_mm"] = 150
    write_tasks(inputs/"tasks.jsonl", tasks)
    (directory/"out").mkdir()


def check(rows, records):
    for row, record in zip(rows, records, strict=True):
        name = row["audit_unit_id"]
        label, = record["facts"]["labels"]
        assert label["carrier"] == EXPECTED[name], (name, label)
        geometry = record["observations"][0]["record_inspection"]["geometry"]
        if EXPECTED[name] == "outer_package":
            assert (row["label"], row["reason_code"]) == ("pass", "requirements_satisfied")
            assert label["printed_or_pasted"] is True
            assert geometry["surface_boundary"]["edge_contrast"] > 0
            regions = label["field_sources"]["printed_or_pasted"]
            assert all(r["material_id"] == name and r["page_index"] == 1 for r in regions)
            assert all(geometry[key] in [r["bbox"] for r in regions]
                       for key in ("label_bbox", "package_bbox", "caption_bbox", "package_caption_bbox"))
        else:
            assert row["label"] == "ambiguous"
            assert label["printed_or_pasted"] is None and label["attachment"] == "unknown"
    assert len(rows) == len(EXPECTED)


def test_flat_package_surfaces(tmp_path):
    prepare(tmp_path)
    trust = tmp_path/"trust"
    trust.mkdir()
    (trust/"config.json").write_text("{}", "utf8")
    build = tmp_path/"build"
    receipt = trust/"build.json"
    result = cli("build", "--rules", official_root()/"01_规则包/基础规则版本.jsonl",
                 "--config", trust/"config.json", "--out", build)
    receipt.write_text(json.dumps(result), "utf8")
    check(*run_batch(tmp_path/"inputs/tasks.jsonl", tmp_path/"out/predictions.jsonl", build, receipt))
