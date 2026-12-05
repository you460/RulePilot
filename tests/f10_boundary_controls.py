"""Build or replay F10 controls through the real page reader and official protocol."""
import argparse
import hashlib
import json
from pathlib import Path
import subprocess
import sys
import tempfile
from uuid import NAMESPACE_URL,uuid5

sys.path.insert(0,str(Path(__file__).resolve().parents[1]/"backend"))
from app.cli.f10_boundary import inspect_page
from app.rules import r057,r059
from app.protocol.validation import validate_semantics

def cases():
    for key,pages,label in [
        ("printed",["printed"],"pass"),("attached",["attached"],"pass"),("cut",["cut"],"reject"),
        ("hidden",["hidden"],"ambiguous"),("both-empty",["empty"],"reject"),
        ("only-package-missing",["packonly"],"ambiguous"),("tag-alone",["tagonly"],"ambiguous"),
        ("no-stitch",["tagblank","tagonly"],"ambiguous"),("one-suffices",["hidden","printed"],"pass"),
        ("no-photos",[],"ambiguous"),("number-inside",["inside"],"pass"),
        ("number-outside",["outside"],"ambiguous"),("two-broken-routes",["tagblank","cut"],"reject")]:
        yield key,"R057",pages,{"required_faces":["front"]},label,"applicable"
    for key,page,practice,color,label,app in [
        ("ring","ring",True,"红色","pass","applicable"),("disk","disk",True,"黄色","reject","applicable"),
        ("blank","blank",True,"绿色","reject","applicable"),("covered","covered",True,"绿色","ambiguous","applicable"),
        ("back","back",True,"绿色","ambiguous","applicable"),("blue-ring","ring",True,"蓝色","ambiguous","applicable"),
        ("blue-blank","blank",True,"蓝盒","ambiguous","applicable"),("blue-no-photos",None,True,"蓝色练习盒","ambiguous","applicable"),
        ("non-practice","ring",False,"蓝色","pass","not_applicable"),("identity-unknown","blank",None,"蓝色","ambiguous","unknown"),
        ("color-unknown","ring",True,None,"ambiguous","applicable")]:
        meta={"scenario":{} if practice is None else {"is_practice_box":practice}}
        if color is not None:
            meta["declared_color_name"]=color
        yield key,"R059",[page] if page else [],meta,label,app

def save(path,data):
    path.write_text(json.dumps(data,ensure_ascii=False,indent=2),"utf8")

def build(root):
    inputs=root/"inputs"
    inputs.mkdir(parents=True)
    tasks=[]
    expected={}
    with tempfile.TemporaryDirectory() as tmp:
        subprocess.run(["pwsh","-NoProfile","-File",str(Path(__file__).with_name("f10_boundary_images.ps1")),tmp],check=True)
        subprocess.run(["pwsh","-NoProfile","-File",str(Path(__file__).with_name("f10_boundary_position.ps1")),tmp],check=True)
        for key,rule,images,meta,label,app in cases():
            uid=uuid5(NAMESPACE_URL,"boundary/"+key).hex
            materials=[]
            for i,img in enumerate(images):
                data=(Path(tmp)/(img+".png")).read_bytes()
                name=hashlib.sha256(data).hexdigest()+".png"
                (inputs/name).write_bytes(data)
                material=dict(material_id=f"m{i}",page_index=1,media_type="image/png",relative_path=name,
                              role="tag_photos" if img=="tagonly" else "package_photos")
                materials.append(material)
                meta.setdefault("material_context",{})[material["material_id"]]={"face_id":"back" if img=="back" else "front"}
            task=dict(audit_unit_id=uid,sample_id=uid,rule_id=rule,rule_version="3.0",review_date="2026-12-05",metadata=meta,materials=materials)
            validate_semantics("input",task)
            tasks.append(task)
            expected[uid]=[rule,label,app]
    (inputs/"tasks.jsonl").write_text("".join(json.dumps(t,ensure_ascii=False)+"\n" for t in tasks),"utf8")
    save(root/"expected.json",expected)

def verify(root,out):
    r057.readiness()
    r059.readiness()
    results=[]
    cache={}
    expected=json.loads((root/"expected.json").read_bytes())
    for case,line in zip(cases(),(root/"inputs/tasks.jsonl").read_bytes().splitlines(),strict=True):
        task=json.loads(line)
        uid=task["audit_unit_id"]
        module=r057 if task["rule_id"]=="R057" else r059
        shortcut=module is r059 and r059.condition(task["metadata"]) is not None
        facts=[]
        logs=[]
        if not shortcut:
            for m in task["materials"]:
                data=(root/"inputs"/m["relative_path"]).read_bytes()
                key=(hashlib.sha256(data).hexdigest(),m["material_id"],m["page_index"],m["role"])
                if key not in cache:
                    log={}
                    cache[key]=(inspect_page(data,m,log),log)
                fact,log=cache[key]
                facts.append(fact)
                logs.append(log)
        result=module.evaluate(task,facts)
        full=dict(result,rule_id=task["rule_id"],rule_version="3.0",audit_unit_id=uid,
                  execution_status="completed",artifact_version="local",latency_ms=0,cost_units=None,trace_id=uid)
        validate_semantics("output",full,task=task,expected_artifact_version="local")
        actual=[task["rule_id"],result["label"],result["applicability"]]
        results.append(dict(case=case[0],actual=actual,expected=expected[uid],facts=[p.model_dump(exclude_none=True) for p in facts],
                            logs=logs,result=full))
    save(out,results)
    bad=[(r["case"],r["actual"]) for r in results if r["actual"]!=r["expected"]]
    print(len(results)-len(bad),"/",len(results),bad)
    assert not bad
    by_case={r["case"]:r for r in results}
    for key in ("attached","cut"):
        tag=next(s for s in by_case[key]["facts"][0]["surfaces"] if s["carrier"]=="tag")
        assert tag["number_region"]["bbox"] and tag["link_region"]["bbox"]
    assert by_case["number-inside"]["facts"][0]["surfaces"][0]["number"]=="present"
    assert by_case["number-outside"]["facts"][0]["surfaces"][0]["number"]=="absent"
    assert by_case["ring"]["facts"][0]["surfaces"][0]["rings"]
    assert not by_case["covered"]["facts"][0]["surfaces"][0]["marks_complete"]
    assert all(not by_case[key]["logs"] for key in ("non-practice","identity-unknown","blue-ring","blue-blank","blue-no-photos"))
    for scenario in (None,[],{"is_practice_box":1}):
        assert r059.condition({"scenario":scenario})["applicability"]=="unknown"

if __name__=="__main__":
    parser=argparse.ArgumentParser()
    parser.add_argument("mode",choices=["build","verify"])
    parser.add_argument("root",type=Path)
    parser.add_argument("--output",type=Path)
    args=parser.parse_args()
    if args.mode=="build":
        build(args.root)
    else:
        verify(args.root,args.output or args.root/"verified.json")
