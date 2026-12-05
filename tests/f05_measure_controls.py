"""Rebuild or independently verify the F05 colour/size image controls."""
import argparse
import hashlib
import json
from pathlib import Path
import shutil
import subprocess
import sys
import tempfile
from uuid import NAMESPACE_URL, uuid5

ROOT=Path(__file__).resolve().parents[1]
sys.path.insert(0,str(ROOT/"backend"))
from app.cli.f05_measure import inspect_page
from app.protocol.validation import validate_semantics
from app.rules import r028, r030
from app.rules.f05_measure import MeasurePage


def write(path,data):
    path.write_text(json.dumps(data,ensure_ascii=False,indent=2),"utf8")


def cases():
    for name,img,version,label in [
        ("blue-ok","blue","蓝版","pass"), ("blue-wrong","yellow","蓝版","reject"),
        ("yellow-ok","yellow","黄版","pass"), ("yellow-wrong","blue","黄版","reject"),
        ("two","both","黄版","pass"), ("outside","outside","蓝版","reject"),
        ("mono","neutral","黄版","ambiguous"), ("cover","occluded","蓝版","ambiguous"),
        ("boundary","unframed","蓝版","ambiguous"), ("empty","empty","蓝版","reject")]:
        yield name,"R028",img,{"scenario":{"declared_color_version":version}},label,"applicable","package_photos"
    for name,meta,label,app,role in [
        ("gray-mode",{"declared_color_name":"蓝版","image_color_mode":"grayscale"},"ambiguous","applicable","package_photos"),
        ("missing",{},"ambiguous","unknown","package_photos"),
        ("malformed",{"scenario":[],"declared_color_name":"蓝版"},"ambiguous","unknown","package_photos"),
        ("other",{"scenario":{"declared_color_version":"红版"}},"pass","not_applicable","package_photos"),
        ("conflict",{"declared_color_name":"黄版","scenario":{"declared_color_version":"蓝版"}},"ambiguous","unknown","package_photos"),
        ("role",{"declared_color_name":"蓝版"},"ambiguous","applicable","instruction_photos")]:
        yield name,"R028","blue",meta,label,app,role
    for name,img,flag,label in [
        ("equal","equal",True,"pass"),("minus-one","lower",True,"reject"),("plus-one","higher",True,"pass"),
        ("nonstandard","equal",False,"ambiguous"),("unknown-view","equal",None,"ambiguous"),
        ("wrong-group","split",True,"ambiguous"),("occluded","masked",True,"ambiguous"),
        ("unbounded","unbounded",True,"ambiguous"),("perspective","tilted",True,"ambiguous")]:
        meta={"material_context":{"m":{"is_standard_front_view":flag}}} if flag is not None else {}
        yield name,"R030",img,meta,label,"applicable","package_photos"
    yield "invalid-context","R030","equal",{"material_context":[]},"ambiguous","applicable","package_photos"


def build(root):
    inputs=root/"inputs"
    inputs.mkdir(parents=True,exist_ok=False)
    expected={}
    tasks=[]
    with tempfile.TemporaryDirectory() as tmp:
        subprocess.run([shutil.which("pwsh"),"-NoProfile","-File",str(Path(__file__).with_name("f05_measure_images.ps1")),
                        "-Directory",tmp],check=True)
        for name,rule,img,meta,label,app,role in cases():
            data=(Path(tmp)/(img+".png")).read_bytes()
            rel=hashlib.sha256(data).hexdigest()+".png"
            (inputs/rel).write_bytes(data)
            uid=uuid5(NAMESPACE_URL,"f05-measure/"+rule+"/"+name).hex
            task=dict(audit_unit_id=uid,sample_id=uuid5(NAMESPACE_URL,"pkg/"+img).hex,rule_id=rule,
                      rule_version="3.0",review_date="2026-12-05",metadata=meta,
                      materials=[dict(material_id="m",page_index=1,role=role,media_type="image/png",relative_path=rel)])
            validate_semantics("input",task)
            tasks.append(task)
            expected[uid]=[rule,label,app]
    (inputs/"tasks.jsonl").write_text("".join(json.dumps(t,ensure_ascii=False)+"\n" for t in tasks),"utf8")
    write(root/"expected.json",expected)


def verify(root, output):
    expected=json.loads((root/"expected.json").read_bytes())
    results=[]
    cases_list=list(cases())
    r028.readiness()
    r030.readiness()
    for case,line in zip(cases_list,(root/"inputs/tasks.jsonl").read_bytes().splitlines(),strict=True):
        task=json.loads(line)
        validate_semantics("input",task)
        m,=task["materials"]
        log={}
        data=(root/"inputs"/m["relative_path"]).read_bytes()
        fact=inspect_page(data,m,log)
        assert MeasurePage.model_validate(fact.model_dump())==fact
        evaluate=r028.evaluate if task["rule_id"]=="R028" else r030.evaluate
        row=evaluate(task,[fact])
        uid=task["audit_unit_id"]
        actual=[task["rule_id"],row["label"],row["applicability"]]
        output_row=dict(row,**{k:task[k] for k in ("audit_unit_id","rule_id","rule_version")},
                        execution_status="completed",artifact_version="local-f05-check",trace_id=uid,
                        latency_ms=0,cost_units=None)
        validate_semantics("output",output_row,task=task,expected_artifact_version="local-f05-check")
        results.append(dict(case=case[0],unit=uid,expected=expected[uid],actual=actual,matched=actual==expected[uid],
                            sha256=hashlib.sha256(data).hexdigest(),facts=fact.model_dump(exclude_none=True),
                            observation=log,evidence=row["evidence"]))
    write(output,results)
    mismatches=[(r["case"],r["actual"]) for r in results if not r["matched"]]
    print(f"{len(results)-len(mismatches)}/{len(results)}",ascii(mismatches))
    assert not mismatches
    by_case = {r["case"]: r for r in results}
    for name, delta in (("equal",0),("minus-one",-1),("plus-one",1)):
        group = by_case[name]["facts"]["group"]
        assert 2*group["badge_height"]-3*group["character_height"] == 2*delta
        assert len(group["characters"]) == 4
    for name in ("wrong-group","occluded","unbounded","perspective"):
        assert "group" not in by_case[name]["facts"]
    assert [d["colour"] for d in by_case["outside"]["facts"]["dots"]] == ["yellow"]
    assert sorted(d["colour"] for d in by_case["two"]["facts"]["dots"]) == ["blue","yellow"]
    assert r028.condition({"scenario": []})["applicability"] == "unknown"
    for name in ("missing","malformed","other","conflict"):
        unit = by_case[name]["unit"]
        task = next(t for t in map(json.loads,(root/"inputs/tasks.jsonl").read_bytes().splitlines())
                    if t["audit_unit_id"]==unit)
        assert r028.evaluate(task,[]) == r028.condition(task["metadata"])


if __name__=="__main__":
    parser=argparse.ArgumentParser()
    parser.add_argument("action",choices=["build","verify"])
    parser.add_argument("root",type=Path)
    parser.add_argument("--output",type=Path)
    args=parser.parse_args()
    if args.action=="build":
        build(args.root)
    else:
        verify(args.root,args.output or args.root/"verified.json")
