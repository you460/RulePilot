"""Candidate B001 option must earn negative evidence on a complete, single-record image."""
import shutil
import subprocess
from pathlib import Path

from test_b001_carrier import make_scene_task
from app.cli.b001_extract import extract
from app.rules.b001 import evaluate_b001


def test_review_closed_number_only_label(tmp_path):
    inputs = tmp_path / "inputs"
    out = tmp_path / "out"
    inputs.mkdir()
    out.mkdir()
    for script in ("b001_evidence_images.ps1", "b001_review_images.ps1"):
        subprocess.run([shutil.which("pwsh"), "-NoProfile", "-File",
                        str(Path(__file__).with_name(script)), "-Directory", str(inputs)], check=True)
    shutil.copyfile(inputs / "same.png", inputs / "proof.png")
    for name in ("closed", "covered", "model-visible", "void-mark", "open-edge", "text-only"):
        task = make_scene_task(name)
        baseline = extract(task, inputs, out, [])
        observations = []
        candidate = extract(task, inputs, out, observations, review_evidence=True)
        label, = candidate["labels"]
        prediction = evaluate_b001(task, candidate, artifact_version="review-test", trace_id="one").prediction
        if name == "closed":
            old = evaluate_b001(task, baseline, artifact_version="base-test", trace_id="base").prediction
            assert (old["label"], old["reason_code"]) == ("ambiguous", "void_state_unknown")
            assert (prediction["label"], prediction["reason_code"]) == ("reject", "model_absent")
            region, = label["field_sources"]["model"]
            assert region == dict(material_id=name, page_index=1,
                                  bbox=observations[0]["record_inspection"]["frame_bbox"])
            assert label["model"]["status"] == "absent" and label["voided"] == "no"
        else:
            assert baseline == candidate
            assert label["model"]["status"] != "absent"
            if name == "void-mark":
                assert label["voided"] == "yes"
            if name == "text-only":
                assert label["carrier"] == "unknown" and label["printed_or_pasted"] is None
