"""Generate and independently replay synthetic certificate tasks. No gold inputs."""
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
from app.cli.f08_status import inspect_page,ordinary
from app.cli.official import official_root
from app.protocol.validation import validate_semantics
from app.rules import r044,r046

def save(path,obj):
    path.write_text(json.dumps(obj,ensure_ascii=False,indent=2),"utf8")

def cases():
    for name,img,review,label in [
        ("start","regular","2024-02-28","pass"),("end","regular","2024-03-01","pass"),
        ("within","regular","2024-02-29","pass"),("before","regular","2024-02-27","reject"),
        ("after","regular","2024-03-02","reject"),("illegal","invalid","2024-02-29","reject"),
        ("inverted","reversed","2024-02-28","reject"),("missing","missing","2024-02-28","reject"),
        ("role-content","wrong-title","2024-02-29","ambiguous"),("official-layout","same","2028-01-01","pass")]:
        yield name,"R044",[img],review,label,{}
    for name,img,label in [("void","void","reject"),("expired-void","expired-void","reject"),("stamp","stamp","reject"),
                          ("negation","negated","pass"),("blank","no-mark","pass"),("uncertain","unknown","ambiguous"),
                          ("covered","mask","ambiguous"),("outside","off-card","ambiguous"),
                          ("public-layout-void","old","reject"),("public-layout-active","same","pass")]:
        yield name,"R046",[img],"2025-01-01" if name=="expired-void" else "2024-02-29",label,{}
    for name,same in [("bound",True),("unbound",False)]:
        ctx={"m0":{"document_id":"x"},"m1":{"document_id":"x" if same else "y"}}
        yield name,"R044",["start-only","end-only"],"2024-02-29","pass" if same else "ambiguous",dict(material_context=ctx)
    yield "void-priority","R046",["mask","void"],"2024-02-29","reject",{}
    for img,label in [("active-form","pass"),("negated-form","pass"),("blur-form","ambiguous"),
                      ("void-form","reject"),("both-form","reject"),("id-active","pass"),("id-gap","ambiguous")]:
        yield img,"R046",[img],"2024-02-29",label,{}

def build(root):
    inputs=root/"inputs"
    inputs.mkdir(parents=True)
    tasks=[]
    expected={}
    with tempfile.TemporaryDirectory() as tmp:
        for script in ("f08_status_images.ps1","b001_evidence_images.ps1"):
            subprocess.run([shutil.which("pwsh"),"-NoProfile","-File",str(Path(__file__).with_name(script)),"-Directory",tmp],check=True)
        for name,rule,images,day,label,meta in cases():
            mats=[]
            for i,img in enumerate(images):
                data=(Path(tmp)/(img+".png")).read_bytes()
                file=hashlib.sha256(data).hexdigest()+".png"
                (inputs/file).write_bytes(data)
                mats.append(dict(material_id=f"m{i}",relative_path=file,page_index=1,media_type="image/png",role="certificate_pages"))
            uid=uuid5(NAMESPACE_URL,"status/"+name).hex
            t=dict(audit_unit_id=uid,sample_id=uuid5(NAMESPACE_URL,uid).hex,rule_id=rule,rule_version="3.0",review_date=day,metadata=meta,materials=mats)
            validate_semantics("input",t)
            tasks.append(t)
            expected[uid]=[rule,label,"applicable"]
    (inputs/"tasks.jsonl").write_text("".join(json.dumps(t,ensure_ascii=False)+"\n" for t in tasks),"utf8")
    save(root/"expected.json",expected)

def verify(root,out):
    expected=json.loads((root/"expected.json").read_bytes())
    r044.readiness()
    r046.readiness()
    assert ordinary("材料编号:QLAB一751239","材料编号:QLAB-巧1239")
    assert not ordinary("材料编号:QLAB-123","覆盖型号:XR123")
    assert not ordinary("材料编号:QLAB作废","材料编号:QLAB作废")
    rows=[]
    for case,t in zip(cases(),map(json.loads,(root/"inputs/tasks.jsonl").read_bytes().splitlines()),strict=True):
        facts=[]
        logs=[]
        for m in t["materials"]:
            data=(root/"inputs"/m["relative_path"]).read_bytes()
            log={"sha256":hashlib.sha256(data).hexdigest()}
            facts.append(inspect_page(data,m,log))
            logs.append(log)
        uid=t["audit_unit_id"]
        rule=t["rule_id"]
        row=(r044 if rule=="R044" else r046).evaluate(t,facts)
        full=dict(row,execution_status="completed",cost_units=None,latency_ms=0,artifact_version="local",trace_id=uid,
                  rule_id=rule,rule_version="3.0",audit_unit_id=uid)
        validate_semantics("output",full,task=t,expected_artifact_version="local")
        rows.append(dict(case=case[0],actual=[rule,row["label"],row["applicability"]],expected=expected[uid],
                         facts=[p.model_dump(exclude_none=True) for p in facts],logs=logs,output=full))
    save(out,rows)
    bad=[r["case"] for r in rows if r["actual"]!=r["expected"]]
    print(len(rows)-len(bad),"/",len(rows),bad)
    assert not bad
    by_case={r["case"]:r for r in rows}
    for name in ("active-form","negated-form","id-active"):
        assert by_case[name]["facts"][0]["complete"]
        mark,=by_case[name]["facts"][0]["marks"]
        assert mark["state"]=="active" and mark["source"]["bbox"]
    assert by_case["id-gap"]["logs"][0]["mask_px"]
    assert by_case["both-form"]["output"]["reason_code"]=="certificate_void"
    for field in by_case["end"]["facts"][0]["dates"]:
        assert field["source"]["bbox"] in [v["bbox"] for v in by_case["end"]["output"]["evidence"]]
    assert by_case["illegal"]["output"]["reason_code"]=="invalid_validity_date"

def public_probe(root):
    src=official_root()/"03_公开开发集/inputs"
    for t in map(json.loads,(src/"audit_inputs.jsonl").read_bytes().splitlines()):
        cert=next((m for m in t["materials"] if m["role"]=="certificate_pages"),None)
        if cert and t["rule_id"]=="B001":
            data=(src/cert["relative_path"]).read_bytes()
            log={}
            page=inspect_page(data,cert,log)
            save(root/"public-probe.json",dict(original_unit=t["audit_unit_id"],material=cert,sha256=hashlib.sha256(data).hexdigest(),
                                              facts=page.model_dump(exclude_none=True),observation=log))
            return
    raise RuntimeError("no public B001 certificate")

if __name__=="__main__":
    p=argparse.ArgumentParser()
    p.add_argument("action",choices=["build","verify","public"])
    p.add_argument("root",type=Path)
    p.add_argument("--output",type=Path)
    a=p.parse_args()
    if a.action=="build": build(a.root)
    elif a.action=="public": public_probe(a.root)
    else: verify(a.root,a.output or a.root/"verified.json")
