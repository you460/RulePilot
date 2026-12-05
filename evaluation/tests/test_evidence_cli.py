"""Formal CLI controls; the source page, reports and immutable hashes survive in basetemp."""
import json
import hashlib
from pathlib import Path
import subprocess
import sys
from uuid import uuid4

ROOT=Path(__file__).resolve().parents[2]


def digest(path):
    return hashlib.sha256(path.read_bytes()).hexdigest()


def test_evidence_and_quality(tmp_path):
    source=tmp_path/"inputs"
    source.mkdir()
    img=source/(uuid4().hex+".png")
    subprocess.run(["powershell.exe","-NoProfile","-NonInteractive","-File",
                    str(Path(__file__).with_name("evidence_page.ps1")),str(img)],check=True,timeout=30)
    mid=uuid4().hex
    first=[0.07,0.06,0.55,0.29]
    second=[0.21,0.37,0.75,0.61]
    empty=[0.08,0.70,0.51,0.93]
    variants=[("inside",mid,7,first,"CODE: 324678"),("changed",mid,7,first,"CODE: 128456"),
              ("moved",mid,7,second,"CODE: 324678"),("unreadable",mid,7,empty,"CODE: 324678"),
              ("bad_id","other",7,first,"CODE: 324678"),("bad_page",mid,8,first,"CODE: 324678"),
              ("bad_box",mid,7,[0.8,0.2,0.1,0.4],"CODE: 324678"),
              ("free_text",mid,7,first,"The label is attached"),("absent_file","missing",9,first,"CODE: 324678")]
    tasks=[];outputs=[];refs=[]
    for name,material,page,box,fact in variants:
        keys=dict(audit_unit_id=uuid4().hex,rule_id="TEST",rule_version="1.0")
        tasks.append(dict(**keys,sample_id="synthetic",review_date="2030-01-01",metadata={},
            materials=[dict(material_id=mid,role="package_photos",relative_path=img.name,page_index=7,media_type="image/png"),
                       dict(material_id="missing",role="package_photos",relative_path="absent.png",page_index=9,media_type="image/png")]))
        outputs.append(dict(**keys,execution_status="completed",label="pass",applicability="applicable",
            reason_code="synthetic",reason="fixture",trace_id=uuid4().hex,artifact_version="fixture",latency_ms=1,
            cost_units=None,evidence=[dict(material_id=material,page_index=page,bbox=box,fact=fact)]))
        refs.append(dict(**keys,label="pass",applicability="applicable"))
    paths=[source/"inputs.jsonl",tmp_path/"outputs.jsonl",tmp_path/"synthetic-truth.jsonl"]
    for path,items in zip(paths,[tasks,outputs,refs]):
        path.write_bytes(b"".join((json.dumps(item)+"\n").encode() for item in items))
    tracked=[*paths,img,ROOT/"backend/app/cli/__main__.py",ROOT/"backend/app/cli/windows_ocr.ps1"]
    before={p.name:digest(p) for p in tracked}
    for plugin in ("evidence","quality"):
        out=tmp_path/(plugin+".json")
        args=[sys.executable,"-B","-m","app.cli","evaluate","--plugin",plugin,"--inputs",str(paths[0]),
              "--outputs",str(paths[1]),"--references",str(paths[2]),"--out",str(out)]
        result=subprocess.run(args,cwd=ROOT/"backend",capture_output=True,timeout=150)
        assert result.returncode==0,(result.stdout,result.stderr)
        receipt=json.loads(result.stdout)
        assert receipt["worker_pid"] and receipt["report_sha256"]==digest(out)
        (tmp_path/(plugin+"-receipt.json")).write_text(json.dumps(dict(argv=args,**receipt),indent=2),"utf8")
    report=json.loads((tmp_path/"evidence.json").read_bytes())
    rows=report["diagnostics"]
    assert [r["content_status"] for r in rows]==["supported","contradicted","contradicted","unknown",
        "unverified","unverified","unverified","unverified","unknown"],rows[:4]
    assert [r["grounded"] for r in rows]==[True,False,False,None,None,None,None,None,None]
    assert [rows[i]["issues"] for i in (4,5,6)]==[["material_not_in_task"],["wrong_source_page"],["invalid_bbox"]]
    assert rows[0]["crop_xyxy"]==rows[1]["crop_xyxy"] and rows[2]["crop_xyxy"]!=rows[0]["crop_xyxy"]
    assert all(rows[i]["page_sha256"]==digest(img) for i in range(4))
    assert rows[8]["page_status"]=="material_read_failed"
    assert report["metrics"]==dict(evidence_count=9,valid_references=6,invalid_references=3,
                                   supported=1,contradicted=2,unknown=2,unverified=4)
    after={p.name:digest(p) for p in tracked}
    assert before==after
    (tmp_path/"checks.json").write_text(json.dumps(dict(before=before,after=after,cases=[
        dict(case=v[0],unit=t["audit_unit_id"]) for v,t in zip(variants,tasks)]),indent=2),"utf8")


def test_outside_page_is_rejected(tmp_path):
    folder=tmp_path/"tasks"
    folder.mkdir()
    inputs=folder/"inputs.jsonl"
    outputs=tmp_path/"outputs.jsonl"
    refs=tmp_path/"synthetic-truth.jsonl"
    task=dict(audit_unit_id="u",sample_id="s",rule_id="R",rule_version="1",review_date="2030-01-01",
              metadata={},materials=[dict(material_id="m",page_index=1,role="source",
                                         media_type="image/png",relative_path="../outside.png")])
    inputs.write_text(json.dumps(task),"utf8")
    outputs.write_text(json.dumps(dict(audit_unit_id="u",rule_id="R",rule_version="1",
        evidence=[dict(material_id="m",page_index=1,bbox=[0,0,1,1],fact="CODE: 4567")])),"utf8")
    refs.write_bytes(b"")
    out=tmp_path/"report.json"
    p=subprocess.run([sys.executable,"-B","-m","app.cli","evaluate","--plugin","evidence",
        "--inputs",str(inputs),"--outputs",str(outputs),"--references",str(refs),"--out",str(out)],
        cwd=ROOT/"backend",capture_output=True,timeout=30)
    receipt=json.loads(p.stdout)
    assert p.returncode==1 and receipt["worker_pid"] is None
    assert receipt["errors"][0]["code"]=="invalid_evaluation_input"
