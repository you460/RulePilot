"""Rebuild fixtures or verify the sealed tasks through the real OCR readers."""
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
from app.cli.f07_parts import inspect_page
from app.protocol.validation import validate_semantics
from app.rules import r040,r042

def save(p,obj):
    p.write_text(json.dumps(obj,ensure_ascii=False,indent=2),"utf8")

def cases():
    for image,label in [("sum","pass"),("edge","pass"),("low","reject"),("decimal","pass"),("over","reject"),
                        ("minus","reject"),("missing","reject"),("covered","ambiguous"),("other-field","ambiguous")]:
        yield image,"R040",image,{},"2024-02-01",label,"applicable","package_photos"
    yield "wrong-role","R040","sum",{},"2024-02-01","ambiguous","applicable","instruction_photos"
    for img,label in [("named-ok","pass"),("named-total","reject"),("named-range","reject"),
                      ("named-negative","reject"),("named-unit","ambiguous")]:
        yield img,"R040",img,{},"2024-02-01",label,"applicable","package_photos"
    statement={"declared_use":"生产后30天内用于练习"}
    for name,day,label in [("before","2024-01-31","reject"),("day0","2024-02-01","pass"),
                           ("day30","2024-03-02","pass"),("day31","2024-03-03","reject")]:
        yield name,"R042","date",statement,day,label,"applicable","package_photos"
    for name,img,meta,label,app in [
        ("printed-claim","claim",{},"pass","applicable"),
        ("no-claim","date",{},"ambiguous","unknown"),
        ("different-use","date",{"declared_use":"展示"},"pass","not_applicable"),
        ("date-missing","expiry",statement,"ambiguous","applicable"),
        ("task-date","expiry",dict(statement,production_date="2024-02-01"),"pass","applicable"),
        ("conflict","date",dict(statement,production_date="2024-02-02"),"ambiguous","applicable"),
        ("invalid","expiry",dict(statement,production_date="2024-02-30"),"ambiguous","applicable")]:
        yield name,"R042",img,meta,"2024-03-02",label,app,"package_photos"

def build(root):
    inputs=root/"inputs"
    inputs.mkdir(parents=True)
    expected={}
    tasks=[]
    with tempfile.TemporaryDirectory() as tmp:
        subprocess.run([shutil.which("pwsh"),"-NoProfile","-File",str(Path(__file__).with_name("f07_parts_images.ps1")),"-Directory",tmp],check=True)
        for name,rule,img,meta,day,label,app,role in cases():
            data=(Path(tmp)/(img+".png")).read_bytes()
            path=hashlib.sha256(data).hexdigest()+".png"
            (inputs/path).write_bytes(data)
            uid=uuid5(NAMESPACE_URL,"parts/"+name).hex
            mat=dict(material_id="m",page_index=1,media_type="image/png",role=role,relative_path=path)
            t=dict(audit_unit_id=uid,sample_id=uuid5(NAMESPACE_URL,uid).hex,review_date=day,rule_id=rule,
                   rule_version="3.0",metadata=meta,materials=[mat])
            validate_semantics("input",t)
            tasks.append(t)
            expected[uid]=[rule,label,app]
    (inputs/"tasks.jsonl").write_text("".join(json.dumps(t,ensure_ascii=False)+"\n" for t in tasks),"utf8")
    save(root/"expected.json",expected)

def verify(root):
    rec=[]
    expected=json.loads((root/"expected.json").read_bytes())
    r040.readiness()
    r042.readiness()
    for case,t in zip(cases(),map(json.loads,(root/"inputs/tasks.jsonl").read_bytes().splitlines()),strict=True):
        m,=t["materials"]
        data=(root/"inputs"/m["relative_path"]).read_bytes()
        log={}
        fact=inspect_page(data,m,log)
        rule=t["rule_id"]
        uid=t["audit_unit_id"]
        out=(r040 if rule=="R040" else r042).evaluate(t,[fact])
        full=dict(out,rule_id=rule,rule_version="3.0",audit_unit_id=uid,trace_id=uid,latency_ms=0,
                  cost_units=None,artifact_version="local",execution_status="completed")
        validate_semantics("output",full,task=t,expected_artifact_version="local")
        rec.append(dict(case=case[0],actual=[rule,out["label"],out["applicability"]],expected=expected[uid],
                        sha256=hashlib.sha256(data).hexdigest(),fact=fact.model_dump(exclude_none=True),log=log,output=full))
    save(root/"verified.json",rec)
    bad=[(r["case"],r["actual"]) for r in rec if r["actual"]!=r["expected"]]
    print(len(rec)-len(bad),"/",len(rec),bad)
    assert not bad
    by_case={r["case"]:r for r in rec}
    named=by_case["named-ok"]["fact"]["parts"]
    assert {a["name"]:a["percent"] for a in named}=={"棉粒":"25","木粒":"35","纸粒":"40"}
    assert by_case["named-negative"]["fact"]["parts"][0]["percent"]=="-12"
    assert by_case["decimal"]["fact"]["parts"][2]["percent"]=="33.4"
    assert by_case["before"]["output"]["reason_code"]=="outside_window"
    assert by_case["day30"]["fact"]["production"]=="2024-02-01"
    for r in rec:
        for a in r["fact"]["parts"]:
            if r["actual"][0]=="R040":
                assert a["source"]["bbox"] in [e.get("bbox") for e in r["output"]["evidence"]]

if __name__=="__main__":
    p=argparse.ArgumentParser()
    p.add_argument("action",choices=["build","verify"])
    p.add_argument("root",type=Path)
    args=p.parse_args()
    (build if args.action=="build" else verify)(args.root)
