"""Locate vision-extracted fields using OCR on the bound original materials."""
import argparse
from hashlib import sha256
import json
from pathlib import Path
import sys
from uuid import uuid4

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT / "backend"))
from app.cli.b001_extract import ExtractionFailure, recognize
from app.protocol.validation import validate_semantics
from bridge import decide
from localize import refine
from crop_retry import crop_retry

def locate(inputs, traces, *, retry=False):
    tasks = [json.loads(line) for line in inputs.read_bytes().splitlines() if line.strip()]
    by_id = {t["audit_unit_id"]: t for t in traces}
    if len(tasks) != len(traces) or len(by_id) != len(traces) or set(by_id) != {t["audit_unit_id"] for t in tasks}:
        raise ValueError("task IDs differ or are duplicated")
    reports = []
    sources = ("localize.py","locate.py","bridge.py") + (("crop_retry.py",) if retry else ())
    version = "loc-eval-" + sha256(b"".join(Path(__file__).with_name(name).read_bytes() for name in sources)).hexdigest()
    for task in tasks:
        unit = task["audit_unit_id"]
        records = by_id[unit]["evidence"]
        if isinstance(records, dict):
            records = [records]
        evidence = {(r["material_id"], r["page_index"]): r for r in records}
        materials = task["materials"]
        keys = [(m["material_id"], m["page_index"]) for m in materials]
        if set(keys) != evidence.keys() or len(records) != len(evidence) or len(keys) != len(records):
            raise ValueError("material or page differs")
        pages = []
        for material, key in zip(materials, keys):
            source = (inputs.parent / material["relative_path"]).resolve()
            if not source.is_relative_to(inputs.parent.resolve()):
                raise ValueError("material outside input directory")
            raw = source.read_bytes()
            original = evidence[key]
            if sha256(raw).hexdigest() != original["sha256"]:
                raise ValueError("source digest differs")
            try:
                ocr = recognize(raw, material)
            except ExtractionFailure as exc:
                updated, reason = dict(original), exc.code
            else:
                observation = {"material": material, "sha256": original["sha256"], "ocr": ocr}
                updated, reason = refine(dict(original), observation)
                if retry and reason == "no_labelled_row":
                    updated, reason = crop_retry(original, ocr, material, raw, reason)
            if {k:v for k,v in updated.items() if k != "bbox"} != {k:v for k,v in original.items() if k != "bbox"}:
                raise ValueError("localization changed an evidence fact")
            pages.append(dict(original=original, refined=updated, reason=reason))
        trace_id = uuid4().hex
        result = {"audit_unit_id":unit,"pages":pages}
        for key in ("original","refined"):
            prediction = decide(task,[p[key] for p in pages],version,trace_id)
            validate_semantics("output", prediction, task=task, expected_artifact_version=version)
            result[key] = prediction
        reports.append(result)
    return reports

if __name__ == "__main__":
    p = argparse.ArgumentParser(description=__doc__)
    for name in ("inputs","trace","out"):
        p.add_argument("--"+name, required=True, type=Path)
    p.add_argument("--crop-retry", action="store_true", help="try a second OCR read on narrowly eligible pages")
    args = p.parse_args()
    rows = locate(args.inputs, json.loads(args.trace.read_bytes()), retry=args.crop_retry)
    with args.out.open("x",encoding="utf8") as dst:
        json.dump(rows,dst,ensure_ascii=False,indent=2)
