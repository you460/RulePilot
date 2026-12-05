"""Create sealed controls using pixel-derived observations and official task contracts."""
import hashlib
import json
from pathlib import Path
import shutil
import subprocess
import sys

ROOT=Path(__file__).resolve().parents[1]
sys.path.insert(0,str(ROOT/"backend"))
from app.cli.f06_warn import inspect_page
from app.rules import r031,r032,r036
from app.rules.f06_warn import WarningPage
from app.protocol.validation import validate_semantics


CASES={
 "R031":[("whole","pass"),("wrap","pass"),("short","reject"),("typo","reject"),("manual","ambiguous"),("flat-whole","pass"),("flat-short","reject")],
 "R032":[("both","reject"),("indoor","pass"),("outdoor","pass"),("indoor outdoor","ambiguous"),
         ("linked1 linked2","reject"),("linked1 other","pass"),("mask","ambiguous"),("flat-pair","reject"),("flat-indoor","pass")],
 "R036":[("good","pass"),("bad","reject"),("suffix","reject"),("mask","ambiguous"),("flat-good","pass"),("flat-bad","reject"),("flat-mask","ambiguous")]
}


def run(root):
    root.mkdir(parents=True)
    inputs=root/"inputs"
    inputs.mkdir()
    subprocess.run([shutil.which("pwsh"),"-NoProfile","-File",Path(__file__).with_name("f06_warn_images.ps1"),
                    "-Directory",inputs],check=True)
    pages,files,observations={},{},{}
    for png in sorted(inputs.glob("*.png")):
        scene=png.stem
        data=png.read_bytes()
        ident="p-"+hashlib.sha256(data).hexdigest()[:16]
        path=inputs/(ident+".png")
        png.rename(path)
        mat=dict(material_id=ident,page_index=1,role="package_photos",relative_path=path.name,media_type="image/png")
        log={}
        page=inspect_page(data,mat,log)
        pages[scene]=WarningPage.model_validate(page.model_dump())
        files[scene]=mat
        observations[scene]=dict(page=page.model_dump(),trace=log)
    expected,results,tasks={},{},[]
    for rule,cases in CASES.items():
        engine={"R031":r031,"R032":r032,"R036":r036}[rule]
        engine.readiness()
        for index,(scenes,label) in enumerate(cases,1):
            names=scenes.split()
            unit=f"warn-{rule.lower()}-{index:02d}"
            task=dict(audit_unit_id=unit,sample_id=unit,rule_id=rule,rule_version="3.0",metadata={},
                      review_date="2026-12-05",materials=[files[n] for n in names])
            validate_semantics("input",task)
            row=engine.evaluate(task,[pages[n] for n in names])
            validate_semantics("output",dict(row,audit_unit_id=unit,rule_id=rule,rule_version="3.0",
                execution_status="completed",artifact_version="test",trace_id="test",cost_units=None,latency_ms=0),
                task=task,expected_artifact_version="test")
            expected[unit]=[rule,label,"applicable"]
            results[unit]=row
            tasks.append(task)
    for name,obj in [("observations",observations),("expected",expected),("results",results)]:
        (root/(name+".json")).write_text(json.dumps(obj,ensure_ascii=False,indent=2),"utf8")
    (inputs/"tasks.jsonl").write_text("".join(json.dumps(t)+"\n" for t in tasks),"utf8")
    failures={u:(v,results[u]["label"]) for u,v in expected.items() if v[1:]!=[results[u]["label"],results[u]["applicability"]]}
    assert not failures,failures
    print(f"{len(tasks)} image controls passed")


def test_warning_images(tmp_path):
    run(tmp_path/"controls")


if __name__=="__main__":
    run(Path(sys.argv[1]).resolve())
