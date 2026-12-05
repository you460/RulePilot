"""Rebuild sealed identity controls and exercise image reader, rules and output validation."""
import hashlib
import json
from pathlib import Path
import shutil
import subprocess
import sys

ROOT=Path(__file__).resolve().parents[1]
sys.path.insert(0,str(ROOT/"backend"))
from app.cli.f09_identity import inspect_page
from app.rules import r049,r053,r054
from app.rules.f09_identity import IdentityPage
from app.protocol.validation import validate_semantics


CASES={
 "R049":[("pkg cert","QLAB-358267","pass"),("pkg cert","QLAB.358267","reject"),
         ("pkg cert","qlab-358267","reject"),("pkg certOther","QLAB-358267","reject"),
         ("pkg certOther",None,"reject"),("pkg cert",None,"ambiguous"),
         ("pkg certBack","QLAB-358267","ambiguous"),("pkg certEmpty","QLAB-358267","reject"),
         ("pkg","QLAB-358267","ambiguous"),("pkgNested certNested","QLAB-358267","pass"),
         ("pkgShort certShort","ZX-258","pass")],
 "R053":[("pkg annex","photo","pass"),("pkg annexModel","photo","reject"),("pkg annexNumber","photo","reject"),
         ("pkg art","photo","reject"),("pkg annexHalf","photo","reject"),("pkg hidden","photo","ambiguous"),
         ("pkg annex","design","ambiguous"),("pkg annex",None,"ambiguous"),("pkg cert","photo","ambiguous"),("pkg annexHalf annexNumberOnly","photo","reject"),
         ("pkg embeddedArt","photo","reject")],
 "R054":[("cert certB",None,"ambiguous"),("cert certSame",None,"pass"),("cert certVoid",None,"pass"),
         ("cert certUnknown",None,"ambiguous"),("cert certOther",None,"pass"),("cert cert",None,"pass"),
         ("cert certB","same-document","ambiguous"),("certB certNested",None,"ambiguous"),
         ("certB cert",None,"ambiguous")]
}


def dump(path,obj):
    path.write_text(json.dumps(obj,ensure_ascii=False,indent=2),"utf8")


def run(root):
    root.mkdir(parents=True,exist_ok=True)
    inputs=root/"inputs"
    inputs.mkdir()
    subprocess.run([shutil.which("pwsh"),"-NoProfile","-File",Path(__file__).with_name("f09_identity_images.ps1"),
                    "-Directory",inputs],check=True)
    scenes={}
    observations={}
    for png in sorted(inputs.glob("*.png")):
        data=png.read_bytes()
        ident="p-"+hashlib.sha256(data).hexdigest()[:16]
        scene=png.stem
        png.rename(inputs/(ident+".png"))
        material=dict(material_id=ident,page_index=1,role="package_photos" if scene.startswith("pkg") else "certificate_pages",
                      relative_path=ident+".png",media_type="image/png")
        log={}
        page=inspect_page(data,material,log)
        scenes[scene]=(material,page.model_dump())
        observations[ident]=dict(page=page.model_dump(),trace=log)
    tasks,expected,results=[],{},{}
    for rule,cases in CASES.items():
        engine={"R049":r049,"R053":r053,"R054":r054}[rule]
        engine.readiness()
        for index,(names,option,label) in enumerate(cases,1):
            unit=f"identity-{rule.lower()}-{index:02d}"
            ctx={}
            meta={"material_context":ctx}
            if rule=="R049" and option is not None:
                meta["declared_material_number"]=option
            materials,pages=[],[]
            for i,scene in enumerate(names.split()):
                mat,page=scenes[scene]
                if mat in materials:
                    # Identical photo submitted twice under different material IDs.
                    alias=dict(mat,material_id=mat["material_id"]+"-copy")
                    log={}
                    page=inspect_page((inputs/alias["relative_path"]).read_bytes(),alias,log).model_dump()
                    mat=alias
                materials.append(mat)
                pages.append(IdentityPage.model_validate(page))
                if rule=="R053" and scene.startswith("pkg") and option:
                    ctx[mat["material_id"]]={"source_type":option}
                if rule=="R054":
                    ctx[mat["material_id"]]={"document_id":"doc-A" if option=="same-document" else f"doc-{i}"}
            task=dict(audit_unit_id=unit,sample_id=unit,rule_id=rule,rule_version="3.0",
                      review_date="2026-12-05",metadata=meta,materials=materials)
            validate_semantics("input",task)
            row=engine.evaluate(task,pages)
            validate_semantics("output",dict(row,audit_unit_id=unit,rule_id=rule,rule_version="3.0",
                execution_status="completed",artifact_version="test",trace_id="test",cost_units=None,latency_ms=0),
                task=task,expected_artifact_version="test")
            expected[unit]=[rule,label,"applicable"]
            results[unit]=row
            tasks.append(task)
    for name,obj in [("observations",observations),("expected",expected),("results",results)]:
        dump(root/(name+".json"),obj)
    (inputs/"tasks.jsonl").write_text("".join(json.dumps(t)+"\n" for t in tasks),"utf8")
    bad={u:(v,results[u]["label"],results[u]["reason_code"]) for u,v in expected.items()
         if v[1:]!=[results[u]["label"],results[u]["applicability"]]}
    assert not bad,bad
    assert results["identity-r054-01"]["reason_code"]=="same_number_contact_conflict"
    assert results["identity-r054-07"]["reason_code"]!="same_number_contact_conflict"
    for index in (1,8,9):
        row=results[f"identity-r054-{index:02d}"]
        assert row["reason_code"]=="same_number_contact_conflict"
        names={e["fact"] for e in row["evidence"] if e["fact"].startswith("contact")}
        assert len(names)==2
        assert all(e["bbox"] for e in row["evidence"])
    print(f"{len(tasks)} image controls passed")


def test_identity_images(tmp_path):
    run(tmp_path/"controls")


if __name__=="__main__":
    run(Path(sys.argv[1]).resolve())
