"""Validate the generated fixture batch without invoking a business executor."""
import argparse
from collections import Counter
import hashlib
import json
from pathlib import Path
import subprocess
import sys

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE.parents[2] / "backend"))
from app.protocol.validation import validate_semantics


def lines(path):
    return [json.loads(line) for line in path.read_bytes().splitlines()]


def verify(batch):
    tasks = lines(batch/"inputs/tasks.jsonl")
    oracle = lines(batch/"test-only/expectations.jsonl")
    by_id = {row["audit_unit_id"]:row for row in oracle}
    ids = {row["audit_unit_id"] for row in tasks}
    assert len(tasks)==len(oracle)==len(ids)==len(by_id) and ids==by_id.keys()
    checks = Counter()
    paths = set()
    for task in tasks:
        validate_semantics("input",task)
        material, = task["materials"]
        row = by_id[task["audit_unit_id"]]
        assert (task["rule_id"],task["rule_version"])==(row["rule_id"],row["rule_version"])
        assert (material["material_id"],material["page_index"],material["relative_path"])==(
            row["material_id"],row["page_index"],row["path"])
        path=(batch/"inputs"/row["path"]).resolve()
        assert path.is_relative_to((batch/"inputs/pages").resolve()) and path not in paths
        paths.add(path)
        assert hashlib.sha256(path.read_bytes()).hexdigest()==row["sha256"]
        boxes=[row["label_region"],row["package_region"],row["edition_region"],row["qr_region"]]
        for f in row["fields"]:
            boxes.extend([f["line_region"],f["value_region"],f["occluder_region"]])
        for box in filter(None,boxes):
            x,y,r,b=box
            w,h=row["size"]
            assert 0<=x<r<=w and 0<=y<b<=h
        checks[task["rule_id"]]+=1
    assert paths=={f.resolve() for f in (batch/"inputs/pages").iterdir()}
    assert checks==dict(R013=7,R015=8,R016=5,R017=7,R018=5)
    subprocess.run(["pwsh","-NoProfile","-NonInteractive","-File",str(HERE/"check_pixels.ps1"),
                    "-Batch",str(batch.resolve())],check=True)
    print(json.dumps(dict(decoded=len(tasks),by_rule=checks,pixel_pairs=5,
                          expected_labels=Counter(row["expected_label"] for row in oracle))))


if __name__=="__main__":
    if not __debug__:
        raise SystemExit("Verification requires assertions; omit -O")
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument("batch",type=Path)
    verify(parser.parse_args().batch)
