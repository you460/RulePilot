"""Replay a trial with and without source-bound R007 carrier verification."""
from hashlib import sha256
import argparse
import json
from pathlib import Path
import sys
from uuid import uuid4

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0,str(ROOT/"backend"))
from app.cli.b001_extract import recognize, ExtractionFailure
from app.protocol.validation import validate_semantics
from bridge import decide
from carrier import resolve

def replay(tasks, source_dir, records):
    outputs = []
    cache = {}
    seen = set()
    version = "carrier-trial-" + sha256(Path(__file__).with_name("carrier.py").read_bytes()).hexdigest()
    for task in tasks:
        uid = task["audit_unit_id"]
        if uid in seen or task["rule_id"] != "R007":
            raise ValueError("duplicate unit or unsupported rule")
        seen.add(uid)
        before, after, pages = [], [], []
        for material in task["materials"]:
            path = (source_dir/material["relative_path"]).resolve()
            if not path.is_relative_to(source_dir.resolve()):
                raise ValueError("material outside source directory")
            raw = path.read_bytes()
            digest = sha256(raw).hexdigest()
            evidence = records[digest]
            # The frozen read must come from the same original page, even when a task reuses it.
            if evidence["sha256"] != digest or evidence["page_index"] != material["page_index"]:
                raise ValueError("visual evidence digest or page differs")
            if evidence["material_id"] != material["material_id"]:
                raise ValueError("visual evidence material ID differs")
            if digest not in cache:
                try:
                    cache[digest] = recognize(raw,material)
                except ExtractionFailure:
                    cache[digest] = None
            if cache[digest] is None:
                updated, reason = dict(evidence), "ocr_failed"
            else:
                observation = dict(material=material,sha256=digest,ocr=cache[digest])
                updated,reason = resolve(dict(evidence),material,observation)
            for key in ("value","field","material_id","page_index","sha256","bbox"):
                if evidence[key] != updated[key]:
                    raise ValueError("carrier check altered source or transcription")
            before.append(evidence); after.append(updated)
            pages.append(dict(before=evidence,after=updated,reason=reason))
        trace_id=uuid4().hex
        base=decide(task,before,version,trace_id)
        trial=decide(task,after,version,trace_id)
        for pred in (base,trial):
            validate_semantics("output",pred,task=task,expected_artifact_version=version)
        outputs.append(dict(unit=uid,declared=task["metadata"].get("declared_model"),base=base,trial=trial,pages=pages))
    return outputs

if __name__=="__main__":
    p=argparse.ArgumentParser(description=__doc__)
    for name in ("inputs","evidence","out"):
        p.add_argument("--"+name,type=Path,required=True)
    args=p.parse_args()
    tasks=[json.loads(line) for line in args.inputs.read_bytes().splitlines() if line.strip()]
    results=replay(tasks,args.inputs.parent,json.loads(args.evidence.read_bytes()))
    with args.out.open("x",encoding="utf8") as out:
        json.dump(results,out,ensure_ascii=False,indent=2)
