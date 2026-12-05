"""Build sealed PNG tasks or replay observations through the two evaluators."""
import argparse
import hashlib
import json
from pathlib import Path
import shutil
import subprocess
import sys
import tempfile
from uuid import NAMESPACE_URL,uuid5

sys.path.insert(0,str(Path(__file__).resolve().parents[1]/"backend"))
from app.cli.f06_steps import inspect_page
from app.protocol.validation import validate_semantics
from app.rules import r033,r034

def dump(p,body):
    p.write_text(json.dumps(body,ensure_ascii=False,indent=2),"utf8")

def cases():
    for img,lab in [("ordered","pass"),("missing","reject"),("duplicate","reject"),("reverse","reject"),
                    ("switch","reject"),("stepmask","ambiguous"),("cropped","ambiguous")]:
        yield img,"R033",[img],{},lab,"applicable","instruction_photos"
    for img,lab in [("both","pass"),("onlyuse","reject"),("onlystore","reject"),("swapped","reject"),("mask","ambiguous")]:
        yield img,"R034",[img],{"scenario":{"can_disassemble_in_storage":True}},lab,"applicable","instruction_photos"
    for name,scenario,lab,app in [("false",{"can_disassemble_in_storage":False},"pass","not_applicable"),
                                  ("missing-flag",{},"ambiguous","unknown"),("bad-flag",{"can_disassemble_in_storage":"true"},"ambiguous","unknown"),
                                  ("bad-scene",[],"ambiguous","unknown")]:
        yield name,"R034",["both"],{"scenario":scenario},lab,app,"instruction_photos"
    for same in (True,False):
        ctx={"m0":{"document_id":"A"},"m1":{"document_id":"A" if same else "B"}}
        yield "bound" if same else "unbound","R034",["onlyuse","onlystore"],dict(scenario=dict(can_disassemble_in_storage=True),
              material_context=ctx),"pass" if same else "ambiguous","applicable","instruction_photos"
    yield "role","R033",["ordered"],{},"ambiguous","applicable","certificate_pages"
    yield "package","R033",["ordered"],{},"pass","applicable","package_photos"
    for img,rule,label in [("thin-positive","R033","pass"),("thin-duplicate","R033","reject"),
                           ("thin-missing","R033","reject"),("outside-title","R033","pass"),
                           ("thin-store","R034","pass"),("thin-swapped","R034","reject")]:
        meta={"scenario":{"can_disassemble_in_storage":True}} if rule=="R034" else {}
        yield img,rule,[img],meta,label,"applicable","package_photos"

def build(root):
    inputs=root/"inputs"
    inputs.mkdir(parents=True)
    expected={}
    tasks=[]
    with tempfile.TemporaryDirectory() as tmp:
        subprocess.run([shutil.which("pwsh"),"-NoProfile","-File",str(Path(__file__).with_name("f06_steps_images.ps1")),"-Directory",tmp],check=True)
        for name,rule,images,meta,label,app,role in cases():
            mats=[]
            for i,img in enumerate(images):
                data=(Path(tmp)/(img+".png")).read_bytes()
                rel=hashlib.sha256(data).hexdigest()+".png"
                (inputs/rel).write_bytes(data)
                mats.append(dict(material_id=f"m{i}",page_index=1,relative_path=rel,media_type="image/png",role=role))
            uid=uuid5(NAMESPACE_URL,"step/"+name).hex
            task=dict(audit_unit_id=uid,sample_id=uuid5(NAMESPACE_URL,uid).hex,rule_id=rule,rule_version="3.0",
                      review_date="2026-12-05",metadata=meta,materials=mats)
            validate_semantics("input",task)
            tasks.append(task)
            expected[uid]=[rule,label,app]
    (inputs/"tasks.jsonl").write_text("".join(json.dumps(t,ensure_ascii=False)+"\n" for t in tasks),"utf8")
    dump(root/"expected.json",expected)

def verify(root,out):
    expected=json.loads((root/"expected.json").read_bytes())
    records=[]
    r033.readiness()
    r034.readiness()
    for case,t in zip(cases(),map(json.loads,(root/"inputs/tasks.jsonl").read_bytes().splitlines()),strict=True):
        facts=[]
        logs=[]
        for m in t["materials"]:
            data=(root/"inputs"/m["relative_path"]).read_bytes()
            log=dict(sha256=hashlib.sha256(data).hexdigest())
            facts.append(inspect_page(data,m,log))
            logs.append(log)
        uid=t["audit_unit_id"]
        rule=t["rule_id"]
        result=(r033 if rule=="R033" else r034).evaluate(t,facts)
        full=dict(result,audit_unit_id=uid,rule_id=rule,rule_version="3.0",artifact_version="local",
                  trace_id=uid,execution_status="completed",latency_ms=0,cost_units=None)
        validate_semantics("output",full,task=t,expected_artifact_version="local")
        if rule=="R034" and r034.condition(t["metadata"]):
            assert result==r034.evaluate(t,[])
        actual=[rule,result["label"],result["applicability"]]
        records.append(dict(case=case[0],actual=actual,expected=expected[uid],output=full,logs=logs,
                            facts=[f.model_dump(exclude_none=True) for f in facts]))
    dump(out,records)
    bad=[r["case"] for r in records if r["actual"]!=r["expected"]]
    print(len(records)-len(bad),"/",len(records),bad)
    assert not bad
    by_case={r["case"]:r for r in records}
    ordered=by_case["ordered"]["facts"][0]
    assert ordered["complete"] and [r["text"] for r in ordered["lines"]]==["1连接底座","2固定主体","3检查连接"]
    assert all(r["source"]["bbox"] in [e["bbox"] for e in by_case["ordered"]["output"]["evidence"]]
               for r in ordered["lines"])
    assert by_case["stepmask"]["logs"][0]["mask_px"] and by_case["mask"]["logs"][0]["mask_px"]
    assert {e["material_id"] for e in by_case["bound"]["output"]["evidence"]}=={"m0","m1"}
    assert by_case["duplicate"]["output"]["reason_code"]=="step_order"
    assert by_case["swapped"]["output"]["reason_code"]=="conditions_reversed"

if __name__=="__main__":
    p=argparse.ArgumentParser()
    p.add_argument("action",choices=["build","verify"])
    p.add_argument("root",type=Path)
    p.add_argument("--output",type=Path)
    a=p.parse_args()
    if a.action=="build": build(a.root)
    else: verify(a.root,a.output or a.root/"verified.json")
