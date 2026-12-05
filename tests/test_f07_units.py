"""Regenerate the sealed PNG controls and check independent rule evaluations."""
import hashlib
import json
from pathlib import Path
import shutil
import subprocess
import sys

ROOT=Path(__file__).resolve().parents[1]
sys.path.insert(0,str(ROOT/"backend"))
from app.cli.f07_units import inspect_page
from app.rules import r037,r038,r039
from app.rules.f07_units import UnitsPage
from app.protocol.validation import validate_semantics


CASES={
 "R037":[("litre",750,"pass"),("litre",750.001,"reject"),("millilitre",750,"pass"),("cup",750,"reject"),
         ("volumeother",750,"reject"),("mask",750,"ambiguous"),("manual",750,"ambiguous"),("litre",None,"ambiguous")],
 "R038":[("equal",None,"pass"),("heavy",None,"reject"),("light",None,"pass"),("zero",None,"reject"),
         ("negative",None,"reject"),("pound",None,"reject"),("net",None,"reject"),("net gross",None,"ambiguous"),("small-equal",None,"pass"),("large-excess",None,"reject")],
 "R039":[("height",10,"pass"),("height",25,"pass"),("height",25.001,"reject"),("mixed",12.5,"pass"),
         ("reversed",15,"reject"),("feet",15,"reject"),("length",15,"reject"),("height",None,"ambiguous"),("small-mixed",9.5,"pass")]
}


def run(root):
    root.mkdir(parents=True)
    inputs=root/"inputs"
    inputs.mkdir()
    subprocess.run([shutil.which("pwsh"),"-NoProfile","-File",Path(__file__).with_name("f07_units_images.ps1"),
                    "-Directory",inputs],check=True)
    pages,files,obs={},{},{}
    for png in sorted(inputs.glob("*.png")):
        scene=png.stem
        data=png.read_bytes()
        ident="p-"+hashlib.sha256(data).hexdigest()[:16]
        path=inputs/(ident+".png")
        png.rename(path)
        mat=dict(material_id=ident,page_index=1,role="package_photos",relative_path=path.name,media_type="image/png")
        log={}
        page=inspect_page(data,mat,log)
        pages[scene]=UnitsPage.model_validate(page.model_dump())
        files[scene]=mat
        obs[scene]=dict(page=page.model_dump(),trace=log)
    expected,results,tasks={},{},[]
    for rule,cases in CASES.items():
        engine={"R037":r037,"R038":r038,"R039":r039}[rule]
        engine.readiness()
        for index,(scenes,value,label) in enumerate(cases,1):
            names=scenes.split()
            unit=f"units-{rule.lower()}-{index:02d}"
            meta={}
            if value is not None:
                meta["declared_capacity_ml" if rule=="R037" else "declared_height_cm"]=value
            task=dict(audit_unit_id=unit,sample_id=unit,rule_id=rule,rule_version="3.0",metadata=meta,
                      review_date="2026-12-05",materials=[files[n] for n in names])
            validate_semantics("input",task)
            row=engine.evaluate(task,[pages[n] for n in names])
            validate_semantics("output",dict(row,audit_unit_id=unit,rule_id=rule,rule_version="3.0",
                execution_status="completed",artifact_version="test",trace_id="test",cost_units=None,latency_ms=0),
                task=task,expected_artifact_version="test")
            expected[unit]=[rule,label,"applicable"]
            results[unit]=row
            tasks.append(task)
    for name,obj in [("observations",obs),("expected",expected),("results",results)]:
        (root/(name+".json")).write_text(json.dumps(obj,ensure_ascii=False,indent=2),"utf8")
    (inputs/"tasks.jsonl").write_text("".join(json.dumps(t)+"\n" for t in tasks),"utf8")
    failures={u:(v,results[u]["label"]) for u,v in expected.items() if v[1:]!=[results[u]["label"],results[u]["applicability"]]}
    assert not failures,failures
    print(f"{len(tasks)} image controls passed")


def test_units_images(tmp_path):
    run(tmp_path/"controls")


if __name__=="__main__":
    run(Path(sys.argv[1]).resolve())
