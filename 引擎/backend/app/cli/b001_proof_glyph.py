"""Re-evaluate a sole certificate coverage mismatch when its own pixels dispute the OCR word."""
import copy
import json
import os
from pathlib import Path
import re
import subprocess

from app.security.path_policy import PathPolicy, authorize_input, open_input
from .runtime import BuildError, MAX_BYTES, sha


def word_box(ocr, field, word):
    bounds = field["bbox"]
    width, height = ocr["width"], ocr["height"]
    matches = []
    for line in ocr["lines"]:
        for entry in line["words"]:
            if entry["text"] != word:
                continue
            x, y, w, h = entry["rect"]
            cx, cy = (x + w / 2) / width, (y + h / 2) / height
            if bounds[0] < cx < bounds[2] and bounds[1] < cy < bounds[3]:
                matches.append([max(0, x-4), max(0, y-4), min(width, x+w+4), min(height, y+h+4)])
    return matches[0] if len(matches) == 1 else None


def glyph_scores(data, box, observed, declared):
    exe = Path(os.environ["SystemRoot"]) / "System32/WindowsPowerShell/v1.0/powershell.exe"
    script = Path(__file__).with_name("b001_proof_glyph.ps1")
    x, y, right, bottom = box
    args = [str(exe), "-NoProfile", "-NonInteractive", "-File", str(script),
            "-X", str(x), "-Y", str(y), "-W", str(right-x), "-H", str(bottom-y),
            "-Ocr", observed, "-Declared", declared]
    try:
        proc = subprocess.run(args, input=data, capture_output=True, check=True, timeout=30)
        results = json.loads(proc.stdout)
        return max(r["declared"] for r in results), max(r["ocr"] for r in results)
    except (OSError, ValueError, KeyError, TypeError, subprocess.SubprocessError):
        return None


def recheck(task, facts, observations, report, job, versions, cache):
    from .infer import evaluate
    if report.prediction["label"] != "reject":
        return report, facts, None
    rejects = [f for f in report.findings if f.outcome == "reject"]
    if len(rejects) != 1 or rejects[0].code != "model_not_covered" or len(rejects[0].records) != 1:
        return report, facts, None
    certs = [c for c in facts["certificates"] if c["record_id"] == rejects[0].records[0] and c["voided"] == "no"]
    if len(certs) != 1 or len(certs[0].get("covered_models") or []) != 1:
        return report, facts, None
    cert = certs[0]
    raw, = cert["covered_models"]
    declared = task["metadata"].get("declared_model")
    if not isinstance(declared, str) or not re.fullmatch(r"[A-Za-z0-9][A-Za-z0-9-]{1,31}", declared) or len(raw) != len(declared):
        return report, facts, None
    deltas = [(x, y) for x, y in zip(raw, declared) if x != y]
    if len(deltas) != 1 or not set(deltas[0]).issubset({"I", "l", "1"}):
        return report, facts, None
    refs = cert["field_sources"].get("covered_models", [])
    if len(refs) != 1 or not refs[0].get("bbox"):
        return report, facts, None
    ref = refs[0]
    pages = [o for o in observations if o["material"]["material_id"] == ref["material_id"]
             and o["material"]["page_index"] == ref["page_index"] and o["material"]["role"] == "certificate_pages"]
    if len(pages) != 1:
        return report, facts, None
    obs = pages[0]
    box = word_box(obs["ocr"], ref, raw)
    if not box:
        return report, facts, None
    key = (obs["sha256"], tuple(box), raw, declared)
    if key not in cache:
        name = obs["material"]["relative_path"]
        with PathPolicy(Path(job["input"]).parent, job["output_root"], [name], MAX_BYTES, MAX_BYTES) as policy:
            with authorize_input(policy, name) as token, open_input(token) as stream:
                data = stream.read()
        if sha(data) != obs["sha256"]:
            raise BuildError("proof_changed_during_glyph_check")
        if len(cache) >= 64:
            del cache[next(iter(cache))]
        cache[key] = glyph_scores(data, box, raw, declared)
    scores = cache[key]
    event = dict(ocr=raw, declared=declared, source=ref, image_sha256=obs["sha256"], crop=box, status="kept")
    if scores is None:
        event["status"] = "comparison_unavailable"
        return report, facts, event
    alternative, original = scores
    event.update(declared_iou=alternative, ocr_iou=original)
    if alternative < .94 or alternative-original < .08:
        return report, facts, event
    revised = copy.deepcopy(facts)
    current = next(c for c in revised["certificates"] if c["record_id"] == cert["record_id"])
    current.update(covered_models=None, covered_models_status="unreadable")
    review = evaluate(task, revised, versions, report.prediction["trace_id"])
    if review.prediction["execution_status"] != "completed" or review.prediction["label"] != "ambiguous":
        return report, facts, event
    explanation = f"证明覆盖型号初读为“{raw}”，与申报“{declared}”仅差易混字形。该位置的原图与初读拼写不符，覆盖关系需人工核验。"
    review.prediction["reason"] += " " + explanation
    review.prediction["evidence"].append(dict(**ref, fact=explanation))
    event["status"] = "coverage_requires_review"
    return review, revised, event

