"""Synthetic regression by default. The explicit --public run seals all R010 public inputs."""
import argparse
import hashlib
import json
from pathlib import Path
import shutil
import subprocess
from uuid import uuid4

from test_b001_evidence import cli, official_root, validate_semantics
from test_cli_r007 import write_lines
from app.cli.official import RULE_FILES


def digest(data):
    return hashlib.sha256(data).hexdigest()


def run(root, public=False):
    root.mkdir(parents=True)
    trust=root/"trust"
    trust.mkdir()
    config=trust/"config.json"
    config.write_bytes(b"{}")
    rules=trust/"rules.jsonl"
    canonical=(official_root()/RULE_FILES["R010"]).read_bytes().splitlines()
    rules.write_bytes(next(line for line in canonical if json.loads(line)["rule_id"]=="R010")+b"\n")
    artifact=root/"build"
    def invoke(*args,receipt=None):
        with (root/"commands.jsonl").open("a",encoding="utf8") as dst:
            dst.write(json.dumps(dict(args=list(map(str,args)),receipt=str(receipt) if receipt else None))+"\n")
        return cli(*args,receipt=receipt)
    build=invoke("build","--rules",rules,"--config",config,"--out",artifact)
    receipt=trust/"build.json"
    receipt.write_text(json.dumps(build),"utf8")
    loaded=invoke("load","--artifacts",artifact,"--config",config,"--root-sha256",build["root_sha256"],
                  "--rule-id","R010","--rule-version","3.0")
    assert loaded["executor_id"]=="rulepilot.r010.3.0"
    (trust/"load.json").write_text(json.dumps(loaded),"utf8")
    def batch(folder,tasks,original_lines=None):
        inputs=folder/"inputs"
        source=inputs/"tasks.jsonl"
        if original_lines is None:
            write_lines(source,tasks)
        else:
            source.write_bytes(b"\n".join(original_lines)+b"\n")
        out=folder/"out"
        out.mkdir()
        pred=out/"predictions.jsonl"
        result=invoke("infer","--input",source,"--artifacts",artifact,"--out",pred,receipt=receipt)
        trace_file=Path(result["trace"])
        trace=json.loads(trace_file.read_bytes())
        assert trace["root_sha256"]==loaded["root_sha256"]
        assert {"app.cli.r010","app.rules.r010"} <= trace["loaded_modules"].keys()
        entries=[]
        rows=list(map(json.loads,pred.read_bytes().splitlines()))
        for task,row,rec in zip(tasks,rows,trace["records"],strict=True):
            validate_semantics("output",row,task=task,expected_artifact_version=loaded["artifact_version"])
            assert row["trace_id"]==rec["trace_id"] and row["execution_status"]=="completed"
            sources=[]
            for material,obs in zip(task["materials"],rec["observations"],strict=True):
                sha=digest((inputs/material["relative_path"]).read_bytes())
                assert sha==obs["sha256"]
                sources.append(dict(material,sha256=sha))
            entries.append(dict(unit=row["audit_unit_id"],trace_id=rec["trace_id"],sources=sources,
                                label=row["label"],reason_code=row["reason_code"],evidence=row["evidence"],
                                output_line_sha256=digest(pred.read_bytes().splitlines()[len(entries)])))
        def rel(p): return str(p.relative_to(root))
        hashes={rel(p):digest(p.read_bytes()) for p in [rules,config,receipt,artifact/"artifact_manifest.json",
                                                       source,pred,trace_file]}
        (out/"seal.json").write_text(json.dumps(dict(loaded=loaded,hashes=hashes,run=result,
            a1_validated=len(rows),entries=entries),ensure_ascii=False,indent=2),"utf8")
        return rows,trace

    synth=root/"synthetic"
    images=synth/"inputs"
    images.mkdir(parents=True)
    subprocess.run([shutil.which("pwsh"),"-NoProfile","-File",str(Path(__file__).with_name("r010_images.ps1")),
                    "-Directory",str(images)],check=True)
    files={}
    for image in images.glob("*.png"):
        files[image.stem]=uuid4().hex+".png"
        image.rename(images/files[image.stem])
    cases=[("normal","ｘｒ－４０２","pass","main_model_match"),("normal","KT735","reject","compatible_only_match"),
           ("normal","XR4O2","reject","main_model_mismatch"),("swapped","KT735","reject","compatible_only_match"),
           ("mask-main","KT735","ambiguous","main_comparison_unknown"),
           ("mask-compatible","XR402","pass","main_model_match"),("insufficient","XR402","ambiguous","field_scope_unconfirmed"),
           ("normal",None,"ambiguous","main_comparison_unknown")]
    tasks=[dict(audit_unit_id=uuid4().hex,sample_id=uuid4().hex,rule_id="R010",rule_version="3.0",
                review_date="2026-01-01",metadata={"declared_model":declared},materials=[dict(material_id=uuid4().hex,
                page_index=1,role="package_photos",relative_path=files[scene],media_type="image/png")])
           for scene,declared,_,_ in cases]
    rows,trace=batch(synth,tasks)
    for row,rec,case in zip(rows,trace["records"],cases,strict=True):
        assert (row["label"],row["reason_code"])==case[2:], (case,row)
        assert all("bbox" in e for e in row["evidence"])
        fields={f["name"]:f for f in rec["facts"][0]["fields"]}
        if case[0] in {"normal","swapped"}:
            assert fields["主型号"]["values"]==["XR402"] and fields["兼容型号"]["values"]==["KT735"]
            assert (fields["主型号"]["source"]["bbox"][1]<fields["兼容型号"]["source"]["bbox"][1])==(case[0]=="normal")
        if case[0]=="mask-main":
            assert fields["主型号"]["status"]=="unreadable" and fields["兼容型号"]["values"]==["KT735"]
    if public:
        origin=official_root()/"03_公开开发集/inputs"
        folder=root/"public"
        inputs=folder/"inputs"
        inputs.mkdir(parents=True)
        lines=[line for line in (origin/"audit_inputs.jsonl").read_bytes().splitlines() if json.loads(line)["rule_id"]=="R010"]
        tasks=list(map(json.loads,lines))
        assert len(tasks)==4
        for t in tasks:
            validate_semantics("input",t)
            for m in t["materials"]:
                src=(origin/m["relative_path"]).resolve()
                assert src.is_relative_to(origin.resolve())
                dst=inputs/m["relative_path"]
                dst.parent.mkdir(parents=True,exist_ok=True)
                shutil.copyfile(src,dst)
        batch(folder,tasks,lines)


def test_image_controls(tmp_path):
    run(tmp_path/"release")


if __name__=="__main__":
    parser=argparse.ArgumentParser()
    parser.add_argument("directory",type=Path)
    parser.add_argument("--public",action="store_true")
    args=parser.parse_args()
    run(args.directory.resolve(),args.public)
