"""Reapply the frozen visual pilot's local decision rules to its confirmation set."""
import argparse
import hashlib
import json
import math
from pathlib import Path
import sys

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT / "backend"))
from app.protocol.validation import validate_semantics
from bridge import decide

def sha(path):
    return hashlib.sha256(path.read_bytes()).hexdigest()

def replay(inputs, trace_path, lock_path):
    lock = json.loads(lock_path.read_bytes())
    if lock["components"]["bridge.py"] != sha(Path(__file__).with_name("bridge.py")):
        raise ValueError("decision code differs from the frozen bridge")
    if sha(inputs) != lock["confirm_input_sha256"]:
        raise ValueError("confirmation input digest differs")
    tasks = [json.loads(line) for line in inputs.read_bytes().splitlines() if line.strip()]
    traces = [r for r in json.loads(trace_path.read_bytes()) if r["group"] == "confirm"]
    by_id = {r["audit_unit_id"]: r for r in traces}
    if len(tasks) != len(traces) or len(by_id) != len(traces) or set(by_id) != {t["audit_unit_id"] for t in tasks}:
        raise ValueError("unit IDs differ or are duplicated")
    outputs = []
    for task in tasks:
        trace = by_id[task["audit_unit_id"]]
        evidence = trace["evidence"]
        material, = task["materials"]
        path = (inputs.parent / material["relative_path"]).resolve()
        if not path.is_relative_to(inputs.parent.resolve()) or evidence["sha256"] != sha(path):
            raise ValueError("material digest or location differs")
        if (evidence["material_id"], evidence["page_index"]) != (material["material_id"], material["page_index"]):
            raise ValueError("material or source page differs")
        bbox = evidence["bbox"]
        if bbox is not None and not (len(bbox) == 4 and all(type(n) in {int,float} and math.isfinite(n) and 0 <= n <= 1 for n in bbox)
                                     and bbox[0] < bbox[2] and bbox[1] < bbox[3]):
            raise ValueError("invalid evidence coordinates")
        if evidence["status"] == "readable" and not (bbox and isinstance(evidence["value"], str) and evidence["value"].strip()):
            raise ValueError("readable evidence requires a value and region")
        prediction = decide(task, [evidence], lock["version"], trace["trace_id"])
        validate_semantics("output", prediction, task=task, expected_artifact_version=lock["version"])
        outputs.append(prediction)
    return outputs

if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    for name in ("inputs","trace","lock","out"):
        parser.add_argument("--"+name, type=Path, required=True)
    args = parser.parse_args()
    results = replay(args.inputs, args.trace, args.lock)
    with args.out.open("x", encoding="utf8") as dst:
        for row in results:
            dst.write(json.dumps(row, ensure_ascii=False)+"\n")
