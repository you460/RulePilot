"""Regenerate the sealed PNG controls and check independent rule evaluations."""
import hashlib
import json
from pathlib import Path
import shutil
import subprocess
import sys

ROOT=Path(__file__).resolve().parents[1]
sys.path.insert(0,str(ROOT/"backend"))
from app.cli.f08_fields import inspect_page
from app.rules import r043,r045,r047
from app.rules.f08_fields import FieldsPage
from app.protocol.validation import validate_semantics


CASES={
 "R043":[("id",None,"pass"),("record",None,"pass"),("empty",None,"reject"),("footer",None,"reject"),("second",None,"ambiguous"),("unknown",None,"ambiguous"),("manual",None,"ambiguous"),("printed",None,"pass")],
 "R045":[("listed","ax256","pass"),("other","AX-256","reject"),("multi","BX357","pass"),("series","AX256","reject"),("allmodels","AX256","reject"),("wild","AX256","reject"),("covered","AX256","ambiguous"),("listed",None,"ambiguous"),("longmodel","mx26a","pass"),("mixedlist","AX256","reject")],
 "R047":[("version","V2.5","pass"),("version","V2.4","reject"),("version","v2.5","reject"),("decimal","V2.5","reject"),("wrong","V2.5","reject"),("version",None,"ambiguous"),("hidden","V2.5","ambiguous"),("smallversion","R3.7","pass")]
}


def run(root):
    root.mkdir(parents=True)
    inputs=root/"inputs"
    inputs.mkdir()
    subprocess.run([shutil.which("pwsh"),"-NoProfile","-File",Path(__file__).with_name("f08_fields_images.ps1"),
                    "-Directory",inputs],check=True)
    pages,files,obs={},{},{}
    for png in sorted(inputs.glob("*.png")):
        scene=png.stem
        data=png.read_bytes()
        ident="p-"+hashlib.sha256(data).hexdigest()[:16]
        path=inputs/(ident+".png")
        png.rename(path)
        mat=dict(material_id=ident,page_index=1,role="certificate_pages",relative_path=path.name,media_type="image/png")
        log={}
        page=inspect_page(data,mat,log)
        pages[scene]=FieldsPage.model_validate(page.model_dump())
        files[scene]=mat
        obs[scene]=dict(page=page.model_dump(),trace=log)
    expected,results,tasks={},{},[]
    for rule,cases in CASES.items():
        engine={"R043":r043,"R045":r045,"R047":r047}[rule]
        engine.readiness()
        for index,(scenes,value,label) in enumerate(cases,1):
            names=scenes.split()
            unit=f"fields-{rule.lower()}-{index:02d}"
            meta={}
            if value is not None:
                meta["declared_model" if rule=="R045" else "required_document_version"]=value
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


def test_fields_images(tmp_path):
    run(tmp_path/"controls")


if __name__=="__main__":
    run(Path(sys.argv[1]).resolve())

