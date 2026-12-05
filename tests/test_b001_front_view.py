import json
import shutil
import subprocess
from pathlib import Path

from test_b001_carrier import make_scene_task
from app.cli.b001_extract import extract
from app.rules.b001 import evaluate_b001


def make_inputs(inputs):
    inputs.mkdir(parents=True)
    for script in ("b001_evidence_images.ps1", "b001_front_view_images.ps1"):
        subprocess.run([shutil.which("pwsh"), "-NoProfile", "-File",
                        str(Path(__file__).with_name(script)), "-Directory", str(inputs)], check=True)
    shutil.copyfile(inputs/"same.png", inputs/"proof.png")
    tasks = []
    for scene, role, source, face, standard in (
        ("front-label", "package_photos", "photo", "front", True),
        ("front-reordered", "package_photos", "photo", "front", True),
        ("front-ocr-disagree", "package_photos", "photo", "front", True),
        ("sheet", "package_photos", "photo", "front", True),
        ("hangtag", "package_photos", "photo", "front", True),
        ("front-blocked", "package_photos", "photo", "front", True),
        ("front-label", "certificate_pages", "photo", "front", True),
        ("front-label", "package_photos", "design", "front", True),
        ("front-label", "package_photos", "photo", "back", False),
    ):
        t = make_scene_task(scene)
        t["audit_unit_id"] = f"{scene}-{role}-{source}-{face}"
        t["materials"][0]["role"] = role
        t["metadata"]["package_longest_edge_mm"] = 150
        t["metadata"]["material_context"][scene] = dict(source_type=source,face_id=face,is_standard_front_view=standard)
        tasks.append(t)
    (inputs/"tasks.jsonl").write_text("".join(json.dumps(t)+"\n" for t in tasks), encoding="utf8")
    return tasks


def check_case(t, obs, facts, prediction):
    eligible = t["audit_unit_id"] in {"front-label-package_photos-photo-front", "front-reordered-package_photos-photo-front"}
    label, = facts["labels"]
    if eligible:
        assert prediction["label"] == "pass", (t["audit_unit_id"], obs[0]["record_inspection"])
        g = obs[0]["record_inspection"]["geometry"]
        assert g["basis"] == "single_field_label_on_simulated_package_front"
        assert label["printed_or_pasted"] is True
        regions = label["field_sources"]["printed_or_pasted"]
        for k in ("label_bbox", "package_caption_bbox", "model_bbox", "number_bbox"):
            assert dict(material_id=t["materials"][0]["material_id"],page_index=1,bbox=g[k]) in regions
    else:
        assert label["carrier"] == "unknown", t["audit_unit_id"]
        assert prediction["label"] != "pass"


def test_simulated_front_label(tmp_path):
    inputs = tmp_path/"inputs"
    out = tmp_path/"out"
    out.mkdir()
    for task in make_inputs(inputs):
        obs = []
        facts = extract(task, inputs, out, obs, review_evidence=True)
        pred = evaluate_b001(task, facts, artifact_version="front-test", trace_id="one").prediction
        check_case(task, obs, facts, pred)
