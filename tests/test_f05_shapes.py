"""Rebuild the sealed offline image controls in a fresh directory."""
import hashlib
import json
from pathlib import Path
import shutil
import subprocess
import sys

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT/"backend"))
from app.cli.f05_shapes import inspect_page
from app.protocol.validation import validate_semantics
from app.rules import r025, r027, r029
from app.rules.f05_shapes import ShapePage


CASES = {
    "R025": [("ring","pass"),("disk","reject"),("arc","reject"),("letter","reject"),
             ("patch-ring","ambiguous"),("no-declaration","ambiguous"),("other-declaration","pass"),
             ("bad-scenario","ambiguous"),("patch-inside","ambiguous")],
    "R027": [("pair","pass"),("reverse","reject"),("aligned","reject"),("single","reject"),
             ("pair-back","ambiguous"),("undesignated","ambiguous"),("not-frontal","ambiguous"),("bad-context","ambiguous"),("bad-entry","ambiguous")],
    "R029": [("three","pass"),("two","reject"),("four","reject"),("four-void","pass"),
             ("three-void","reject"),("three-outline","pass"),("covered","ambiguous"),("crop","ambiguous"),
             ("duplicate","pass")],
}


def dump(path, obj):
    path.write_text(json.dumps(obj,ensure_ascii=False,indent=2)+"\n","utf8")


def run(folder):
    folder.mkdir(parents=True)
    inputs=folder/"inputs"
    inputs.mkdir()
    subprocess.run([shutil.which("pwsh"),"-NoProfile","-File",Path(__file__).with_name("f05_shapes_images.ps1"),
                    "-Directory",inputs],check=True)
    scenes={}
    for path in sorted(inputs.glob("*.png")):
        contents=path.read_bytes()
        material_id="im-"+hashlib.sha256(contents).hexdigest()[:16]
        scenes[path.stem]=material_id
        path.rename(inputs/(material_id+".png"))
    tasks,expected=[],{}
    for rule,cases in CASES.items():
        for index,(case,label) in enumerate(cases,1):
            scene={"no-declaration":"ring","other-declaration":"disk","undesignated":"pair",
                   "not-frontal":"pair","duplicate":"three","bad-scenario":"ring","bad-context":"pair","bad-entry":"pair"}.get(case,case)
            ident=scenes[scene]
            materials=[dict(material_id=ident,page_index=1,role="package_photos",
                            relative_path=ident+".png",media_type="image/png")]
            ctx=dict(face_id="back" if case=="pair-back" else "front",is_standard_front_view=case!="not-frontal")
            meta=dict(material_context={ident:ctx})
            if case=="undesignated":
                meta={}
            if rule=="R025" and case!="no-declaration":
                meta["scenario"]=dict(declared_mark_type="方标" if case=="other-declaration" else "圆标")
            if case=="bad-scenario":
                meta["scenario"]="invalid"
            if case=="bad-context":
                meta["material_context"]="invalid"
            if case=="bad-entry":
                meta["material_context"]={ident:["front"]}
            if case=="duplicate":
                materials.append(dict(materials[0],material_id="second-view"))
                meta["material_context"]["second-view"]=ctx
            unit=f"f05-{rule.lower()}-{index:02d}"
            task=dict(audit_unit_id=unit,sample_id=unit,rule_id=rule,rule_version="3.0",
                      review_date="2026-12-05",metadata=meta,materials=materials)
            validate_semantics("input",task)
            tasks.append(task)
            app={"no-declaration":"unknown","bad-scenario":"unknown","other-declaration":"not_applicable"}.get(case,"applicable")
            expected[unit]=[rule,label,app]
    dump(folder/"expected.json",expected)
    (inputs/"tasks.jsonl").write_text("".join(json.dumps(t,ensure_ascii=False)+"\n" for t in tasks),"utf8")
    observations,actual={},{}
    for task in tasks:
        pages=[]
        for mat in task["materials"]:
            key=mat["material_id"]
            if key not in observations:
                log={}
                page=inspect_page((inputs/mat["relative_path"]).read_bytes(),mat,log)
                observations[key]=dict(page=page.model_dump(),ocr=log.get("ocr",{}).get("lines",[]))
            pages.append(ShapePage.model_validate(observations[key]["page"]))
        rule=task["rule_id"]
        engine={"R025":r025,"R027":r027,"R029":r029}[rule]
        engine.readiness()
        row=engine.evaluate(task,pages)
        identity={k:task[k] for k in ("audit_unit_id","rule_id","rule_version")}
        probe=dict(row,**identity,execution_status="completed",trace_id="independent-test",
                   artifact_version="independent-test",cost_units=None,latency_ms=0)
        validate_semantics("output",probe,task=task,expected_artifact_version="independent-test")
        actual[task["audit_unit_id"]]=row
    dump(folder/"observations.json",observations)
    dump(folder/"independent-results.json",actual)
    failures={unit:(values,actual[unit]["label"],actual[unit]["applicability"]) for unit,values in expected.items()
              if values[1:]!=[actual[unit]["label"],actual[unit]["applicability"]]}
    assert not failures,failures
    assert [i["kind"] for i in observations[scenes["arc"]]["page"]["icons"]]==["arc"]
    assert [i["kind"] for i in observations[scenes["letter"]]["page"]["icons"]]==["inscribed"]
    assert r025.condition({"scenario": []})["applicability"] == "unknown"
    assert r025.condition({"scenario":{"declared_mark_type":"圆标"}}) is None
    # Even deliberately unusable facts must remain unvisited after a decisive declaration.
    for value,applicability in [(None,"unknown"),("方标","not_applicable")]:
        meta={"scenario":{"declared_mark_type":value}}
        row=r025.evaluate(dict(rule_id="R025",rule_version="3.0",metadata=meta),None)
        assert row["applicability"]==applicability
    print(f"{len(tasks)} controls passed")


def test_shape_controls(tmp_path):
    run(tmp_path/"controls")


if __name__=="__main__":
    run(Path(sys.argv[1]).resolve())
