"""Generate or replay the F09 package/certificate controls without reference data."""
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
from app.cli.f09_spec import inspect_page
from app.protocol.validation import validate_semantics
from app.rules import r051,r052


def save(path,obj):
    path.write_text(json.dumps(obj,ensure_ascii=False,indent=2),"utf8")


def cases():
    for name,pkg,cert,label in [
        ("lower-zero","batch20","interval","pass"),("upper","batch30","interval","pass"),
        ("below","batch19","interval","reject"),("above","batch31","interval","reject"),
        ("fraction","decimal","limits","reject"),("negative","negative","limits","reject"),
        ("bounds","batch20","limits","pass"),("reversed","batch20","reverse","ambiguous"),
        ("wrong-field","batch20","other","ambiguous"),("no-batch","spec-a","interval","reject")]:
        yield name,"R051",[pkg,cert],{},label
    for name,pkg,cert,model,label in [
        ("matched","spec-a","table","p-x42","pass"),("borrowed","spec-b","table","PX42","reject"),
        ("second","spec-b","table","RX18","pass"),("missing-model","spec-a","table",None,"ambiguous"),
        ("not-listed","spec-a","table-only","PX42","reject"),("conflict","spec-a","table-conflict","PX42","reject"),
        ("masked","spec-a","table-mask","PX42","ambiguous"),("no-spec","pkg-only","table","PX42","reject")]:
        yield name,"R052",[pkg,cert],({"declared_model":model} if model is not None else {}),label


    for rule,imgs in [("R051",["batch20","limits"]),("R052",["spec-a","table"])]:
        meta={"material_context":{"m0":{"component_id":"A"},"m1":{"component_id":"B"}}}
        if rule=="R052":meta["declared_model"]="PX42"
        yield rule+"-different-items",rule,imgs,meta,"ambiguous"
    yield "inline","R052",["spec-a","inline"],{"declared_model":"PX42"},"pass"
    for same in (True,False):
        meta={"material_context":{"m1":{"document_id":"doc-A"},"m2":{"document_id":"doc-A" if same else "doc-B"}}}
        yield "same-doc" if same else "different-doc","R051",["batch30","lower-only","upper-only"],meta,"pass" if same else "ambiguous"


    for img,label in [("unit-target","pass"),("unit-other","reject"),("unit-joined","reject")]:
        yield img,"R052",[img,"unit-proof"],{"declared_model":"QA72"},label


def build(root):
    inputs=root/"inputs"
    inputs.mkdir(parents=True)
    tasks=[]
    expected={}
    with tempfile.TemporaryDirectory() as tmp:
        subprocess.run([shutil.which("pwsh"),"-NoProfile","-File",str(Path(__file__).with_name("f09_spec_images.ps1")),"-Directory",tmp],check=True)
        for name,rule,images,meta,label in cases():
            mats=[]
            for i,img in enumerate(images):
                data=(Path(tmp)/(img+".png")).read_bytes()
                file=hashlib.sha256(data).hexdigest()+".png"
                (inputs/file).write_bytes(data)
                mats.append(dict(material_id=f"m{i}",relative_path=file,page_index=1,media_type="image/png",role="package_photos" if i==0 else "certificate_pages"))
            uid=uuid5(NAMESPACE_URL,"spec/"+name).hex
            t=dict(audit_unit_id=uid,sample_id=uuid5(NAMESPACE_URL,uid).hex,rule_id=rule,rule_version="3.0",review_date="2026-12-05",metadata=meta,materials=mats)
            validate_semantics("input",t)
            tasks.append(t)
            expected[uid]=[rule,label,"applicable"]
    (inputs/"tasks.jsonl").write_text("".join(json.dumps(t,ensure_ascii=False)+"\n" for t in tasks),"utf8")
    save(root/"expected.json",expected)


def verify(root,output):
    expected=json.loads((root/"expected.json").read_bytes())
    r051.readiness()
    r052.readiness()
    rows=[]
    cache={}
    for case,t in zip(cases(),map(json.loads,(root/"inputs/tasks.jsonl").read_bytes().splitlines()),strict=True):
        facts=[]
        logs=[]
        for m in t["materials"]:
            data=(root/"inputs"/m["relative_path"]).read_bytes()
            key=(hashlib.sha256(data).hexdigest(),m["material_id"],m["role"],m["page_index"])
            if key not in cache:
                log={"sha256":key[0]}
                cache[key]=inspect_page(data,m,log),log
            fact,log=cache[key]
            facts.append(fact)
            logs.append(log)
        uid=t["audit_unit_id"]
        rule=t["rule_id"]
        row=(r051 if rule=="R051" else r052).evaluate(t,facts)
        full=dict(row,execution_status="completed",cost_units=None,latency_ms=0,artifact_version="local",trace_id=uid,
                  rule_id=rule,rule_version="3.0",audit_unit_id=uid)
        validate_semantics("output",full,task=t,expected_artifact_version="local")
        rows.append(dict(case=case[0],actual=[rule,row["label"],row["applicability"]],expected=expected[uid],facts=[p.model_dump(exclude_none=True) for p in facts],logs=logs,output=full))
    save(output,rows)
    bad=[r["case"] for r in rows if r["actual"]!=r["expected"]]
    print(len(rows)-len(bad),"/",len(rows),bad)
    assert not bad
    by_case={r["case"]:r for r in rows}
    assert by_case["lower-zero"]["facts"][0]["entries"][0]["value"]=="00020"
    pairs=by_case["unit-target"]["logs"][1]["paired_cells"]
    assert [(p["model"],p["spec"]) for p in pairs]==[("QA-72","38 mm"),("NF-85","46 mm")]
    assert by_case["unit-joined"]["facts"][0]["entries"][0]["value"]=="38mm"
    assert by_case["borrowed"]["output"]["reason_code"]=="spec_mismatch"
    assert by_case["different-doc"]["output"]["label"]=="ambiguous"
    for name in ("unit-target","matched","lower-zero"):
        assert {v["material_id"] for v in by_case[name]["output"]["evidence"]}=={"m0","m1"}


if __name__=="__main__":
    p=argparse.ArgumentParser()
    p.add_argument("action",choices=["build","verify"])
    p.add_argument("root",type=Path)
    p.add_argument("--output",type=Path)
    args=p.parse_args()
    if args.action=="build":build(args.root)
    else:verify(args.root,args.output or args.root/"verified.json")
