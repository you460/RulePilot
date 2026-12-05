"""Rebuild F10 image controls and validate actual evidence through the protocol."""
import hashlib
import json
from pathlib import Path
import shutil
import subprocess
import sys

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0,str(ROOT/"backend"))
from app.cli.f10_condition import inspect_page
from app.protocol.validation import validate_semantics
from app.rules import r055, r056, r058
from app.rules.f10_condition import ConditionPage

CHARGING = {"category":"桌面灯","power_mode":"可充电"}
CASES = {
    "R055": [
        ("warn",CHARGING,"pass"), ("absent",CHARGING,"reject"), ("mask",CHARGING,"ambiguous"),
        ("absent",{"category":"组合支架"},"pass","not_applicable"),
        ("absent",{"power_mode":"插电"},"pass","not_applicable"),
        ("warn",{"category":"桌面灯"},"ambiguous","unknown"),
        ("warn",{"category":["桌面灯"],"power_mode":"可充电"},"ambiguous","unknown"),
        ("lower",CHARGING,"ambiguous"), ("",CHARGING,"ambiguous")],
    "R056": [
        ("list",{"declared_quantity":2},"pass"), ("absent",{"declared_quantity":3},"reject"),
        ("empty",{"declared_quantity":2},"reject"), ("mask",{"declared_quantity":2},"ambiguous"),
        ("mask",{"declared_quantity":1},"pass","not_applicable"),
        *[("list",{"declared_quantity":v},"ambiguous","unknown") for v in (True,0,-1,1.5,"2",None)],
        ("list",{},"ambiguous","unknown"),
        ("stacked",{"declared_quantity":4},"pass"), ("pointer",{"declared_quantity":4},"reject"), ("",{"declared_quantity":2},"ambiguous")],
    "R058": [
        ("old",{"production_date":"2025-12-31"},"pass"), ("old",{"production_date":"2026-01-01"},"reject"),
        ("new",{"production_date":"2026-01-01"},"pass"), ("new",{"production_date":"2026-03-09"},"pass"),
        ("lower",{"production_date":"2026-01-01"},"reject"), ("nodash",{"production_date":"2026-04-05"},"reject"),
        ("hidden",{"production_date":"2026-01-01"},"ambiguous"), ("old",{},"ambiguous"),
        ("new",{"production_date":"2026-02-29"},"ambiguous"), ("old",{"production_date":"2024-02-29"},"pass"),
        ("new",{"production_date":"2025-12-31","declared_model":"OLD-258"},"reject"),
        ("absent",{"production_date":"2026-01-05"},"reject"),
        ("old new",{"production_date":"2026-01-01"},"reject"),
        ("hidden old",{"production_date":"2026-01-01"},"reject"), ("",{},"ambiguous")]
}


def dump(path,data):
    path.write_text(json.dumps(data,indent=2,ensure_ascii=False),"utf8")


def run(root):
    inputs=root/"inputs"
    inputs.mkdir(parents=True)
    subprocess.run([shutil.which("pwsh"),"-NoProfile","-File",Path(__file__).with_name("f10_condition_images.ps1"),
                    "-Directory",inputs],check=True)
    scenes,observations={},{}
    for png in sorted(inputs.glob("*.png")):
        data=png.read_bytes()
        ident="p-"+hashlib.sha256(data).hexdigest()[:16]
        role={"lower":"product_photos","nodash":"tag_photos"}.get(png.stem,"package_photos")
        mat=dict(material_id=ident,role=role,page_index=1,relative_path=ident+".png",media_type="image/png")
        log={}
        page=inspect_page(data,mat,log)
        observations[ident]=dict(page=page.model_dump(),trace=log)
        scenes[png.stem]=(mat,ConditionPage.model_validate(page.model_dump()))
        png.rename(inputs/mat["relative_path"])
    dump(root/"observations.json",observations)
    expected,results,tasks={},{},[]
    for rule,cases in CASES.items():
        engine={"R055":r055,"R056":r056,"R058":r058}[rule]
        engine.readiness()
        for n,(scene,metadata,label,*app) in enumerate(cases,1):
            selected=[scenes[s] for s in scene.split()]
            unit=f"condition-{rule.lower()}-{n:02d}"
            task=dict(audit_unit_id=unit,sample_id=unit,rule_id=rule,rule_version="3.0",materials=[mat for mat,page in selected],
                      metadata=metadata,review_date="2025-01-01" if n%2==0 else "2027-12-31")
            validate_semantics("input",task)
            row=engine.evaluate(task,[page for mat,page in selected])
            if engine in (r055,r056) and engine.condition(metadata) is not None:
                assert row==engine.evaluate(task,None)
            else:
                assert all(e.get("bbox") for e in row["evidence"] if "可见" in e["fact"])
            validate_semantics("output",dict(row,audit_unit_id=unit,rule_id=rule,rule_version="3.0",
                execution_status="completed",artifact_version="test",trace_id="test",cost_units=None,latency_ms=0),
                task=task,expected_artifact_version="test")
            expected[unit]=[rule,label,* (app or ["applicable"])]
            results[unit]=row
            tasks.append(task)
    dump(root/"expected.json",expected)
    dump(root/"results.json",results)
    (inputs/"tasks.jsonl").write_text("".join(json.dumps(t,ensure_ascii=False)+"\n" for t in tasks),"utf8")
    failures={u:(v,results[u]["label"],results[u]["reason_code"]) for u,v in expected.items()
              if v[1:]!=[results[u]["label"],results[u]["applicability"]]}
    assert not failures,failures
    stacked=results["condition-r056-13"]["evidence"]
    title=next(e for e in stacked if e["fact"].endswith("：内含物"))
    items=next(e for e in stacked if "灯座、挂钩、支架" in e["fact"])
    assert title["material_id"]==items["material_id"] and title["bbox"][3]<items["bbox"][1]
    assert results["condition-r056-14"]["reason_code"]=="contents_list_missing"
    print(f"{len(tasks)} conditional image controls passed")


def test_condition_images(tmp_path):
    run(tmp_path/"controls")


if __name__=="__main__":
    run(Path(sys.argv[1]).resolve())
