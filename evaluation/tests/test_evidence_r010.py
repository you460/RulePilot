"""Read the sealed synthetic R010 run; never use its inference observations as truth."""
from copy import deepcopy
import hashlib
import json
from pathlib import Path
import subprocess
import sys

ROOT=Path(__file__).resolve().parents[2]
RUN = Path(__file__).parent / "fixtures" / "r010"


def digest(path):
    return hashlib.sha256(path.read_bytes()).hexdigest()


def test_sealed_predictions_and_counterexamples(tmp_path):
    tasks=RUN/"inputs/tasks.jsonl"
    original=RUN/"predictions.jsonl"
    files=[tasks,original,*sorted(tasks.parent.glob("*.png"))]
    before={str(p.relative_to(ROOT)):digest(p) for p in files}
    manifest = json.loads((RUN / "sha256.json").read_bytes())
    assert {p.relative_to(RUN).as_posix(): digest(p) for p in files} == manifest
    refs=tmp_path/"unused-synthetic-truth.jsonl"
    refs.write_bytes(b"")
    def evaluate(path,name):
        out=tmp_path/(name+".json")
        args=[sys.executable,"-B","-m","app.cli","evaluate","--plugin","evidence","--inputs",str(tasks),
              "--outputs",str(path),"--references",str(refs),"--out",str(out)]
        result=subprocess.run(args,cwd=ROOT/"backend",capture_output=True,timeout=150)
        assert result.returncode==0,(result.stdout,result.stderr)
        receipt=json.loads(result.stdout)
        assert receipt["report_sha256"]==digest(out) and receipt["input_sha256"]["outputs"]==digest(path)
        (tmp_path/(name+"-receipt.json")).write_text(json.dumps(dict(argv=args,**receipt),indent=2),"utf8")
        return json.loads(out.read_bytes())
    report=evaluate(original,"original")
    assert report["metrics"]==dict(evidence_count=15,valid_references=15,invalid_references=0,supported=13,
                                    contradicted=0,unknown=0,unverified=2)
    assert all(r["grounded"] is None for r in report["diagnostics"] if "unreadable" in r["fact"])
    rows=[json.loads(line) for line in original.read_bytes().splitlines()]
    changed=deepcopy(rows)
    changes=[]
    def edit(unit,index,key,value,case,expected):
        e=changed[unit]["evidence"][index]
        assert e[key]!=value
        changes.append(dict(unit=changed[unit]["audit_unit_id"],index=index,key=key,before=e[key],after=value,
                            case=case,expected=expected))
        e[key]=value
    main=rows[0]["evidence"][0]["fact"]
    assert "主型号栏" in main and "XR402" in main
    edit(0,0,"fact",main.replace("0","O"),"zero_to_letter","contradicted")
    edit(1,1,"fact",rows[1]["evidence"][1]["fact"].replace("735","736"),"changed_digit","contradicted")
    edit(2,0,"fact",main.replace("主型号栏","兼容型号栏"),"same_value_wrong_field","contradicted")
    swapped=rows[3]["evidence"]
    i=next(i for i,e in enumerate(swapped) if "主型号栏" in e["fact"])
    edit(3,i,"bbox",swapped[1-i]["bbox"],"moved_box","contradicted")
    masked=next(i for i,p in enumerate(rows) if any("主型号栏，unreadable" in e["fact"] for e in p["evidence"]))
    j=next(i for i,e in enumerate(rows[masked]["evidence"]) if "unreadable" in e["fact"])
    edit(masked,j,"fact",main,"occluded_value","unknown")
    changed_file=tmp_path/"changed-predictions.jsonl"
    changed_file.write_bytes(b"".join((json.dumps(p,ensure_ascii=False)+"\n").encode() for p in changed))
    counter=evaluate(changed_file,"controls")
    for c in changes:
        row=next(r for r in counter["diagnostics"] if r["audit_unit_id"]==c["unit"] and r["evidence_index"]==c["index"])
        assert row["reference_status"]=="valid" and row["content_status"]==c["expected"]
        if c["case"] in ("same_value_wrong_field","moved_box"):
            assert row["reason"]=="different_model_field_in_region"
        c["outcome"]=row["content_status"]
    after={str(p.relative_to(ROOT)):digest(p) for p in files}
    assert before==after
    (tmp_path/"checks.json").write_text(json.dumps(dict(changes=changes,before=before,after=after),ensure_ascii=False,indent=2),"utf8")
