"""R014 PNG checks and optional public first run. No references or scoring."""
import argparse
import json
from pathlib import Path
import shutil
import subprocess
from uuid import uuid4

from test_b001_evidence import cli, official_root, validate_semantics
from test_cli_r007 import write_lines
from test_cli_r010 import digest
from app.cli.official import RULE_FILES
from app.rules.r014 import classify


CASES = {
    "leap": ("20240229-007","pass","batch_valid"),
    "common": ("20230229-007","reject","batch_date_invalid"),
    "century": ("19000229-321","reject","batch_date_invalid"),
    "month": ("20241304-023","reject","batch_date_invalid"),
    "joined": ("20240229007","reject","batch_structure"),
    "dot": ("20240229.007","reject","batch_structure"),
    "slash": ("20240229/007","reject","batch_structure"),
    "short": ("20240229-07","reject","batch_structure"),
    "long": ("20240229-0007","reject","batch_structure"),
    "mask": (None,"ambiguous","batch_unconfirmed"),
    "adjacent": (None,"ambiguous","batch_unconfirmed"),
}


def run(root,public=False):
    root.mkdir(parents=True)
    trust=root/"trust"
    trust.mkdir()
    config=trust/"config.json"
    config.write_text("{}","utf8")
    rules=trust/"rules.jsonl"
    official=official_root()
    record=next(line for line in (official/RULE_FILES["R014"]).read_bytes().splitlines()
                if (json.loads(line)["rule_id"],json.loads(line)["version"])==("R014","3.0"))
    rules.write_bytes(record+b"\n")
    def invoke(*args,receipt=None):
        with (root/"commands.jsonl").open("a",encoding="utf8") as stream:
            stream.write(json.dumps(dict(args=list(map(str,args)),receipt=str(receipt) if receipt else None))+"\n")
        return cli(*args,receipt=receipt)

    artifact=root/"build"
    built=invoke("build","--rules",rules,"--config",config,"--out",artifact)
    receipt=trust/"build.json"
    receipt.write_text(json.dumps(built),"utf8")
    loaded=invoke("load","--artifacts",artifact,"--config",config,"--root-sha256",built["root_sha256"],
                  "--rule-id","R014","--rule-version","3.0")
    assert loaded["executor_id"]=="rulepilot.r014.3.0"
    (trust/"load.json").write_text(json.dumps(loaded),"utf8")

    def infer(folder):
        inputs=folder/"inputs"
        source=inputs/"tasks.jsonl"
        out=folder/"out"
        out.mkdir()
        predictions=out/"predictions.jsonl"
        result=invoke("infer","--input",source,"--artifacts",artifact,"--out",predictions,receipt=receipt)
        trace_path=Path(result["trace"])
        trace=json.loads(trace_path.read_bytes())
        assert trace["root_sha256"]==built["root_sha256"]
        assert {"app.rules.r014","app.cli.r014"} <= trace["loaded_modules"].keys()
        entries=[]
        for t,line,rec in zip(map(json.loads,source.read_bytes().splitlines()),predictions.read_bytes().splitlines(),
                              trace["records"],strict=True):
            row=json.loads(line)
            validate_semantics("output",row,task=t,expected_artifact_version=loaded["artifact_version"])
            assert row["trace_id"]==rec["trace_id"] and t["audit_unit_id"]==rec["audit_unit_id"]
            obs,=rec["observations"]
            field,=rec["facts"]
            material,=t["materials"]
            evidence,=row["evidence"]
            assert evidence["material_id"]==material["material_id"] and evidence["page_index"]==material["page_index"]
            assert digest((inputs/material["relative_path"]).read_bytes())==obs["sha256"]
            entries.append(dict(unit=t["audit_unit_id"],material=material,material_sha256=obs["sha256"],
                                status=row["execution_status"],label=row["label"],reason_code=row["reason_code"],
                                field=field,raw=obs.get("raw_line"),trace_id=row["trace_id"],line_sha256=digest(line)))
        files=[source,predictions,trace_path,rules,config,receipt,trust/"load.json",artifact/"artifact_manifest.json"]
        seal=dict(loaded=loaded,run=result,a1_validated=len(entries),entries=entries,
                  hashes={str(p.relative_to(root)):digest(p.read_bytes()) for p in files})
        (out/"seal.json").write_text(json.dumps(seal,indent=2,ensure_ascii=False),"utf8")
        assert not result["errors"] and not result["missing"]
        return entries

    synth=root/"synthetic"
    inputs=synth/"inputs"
    inputs.mkdir(parents=True)
    subprocess.run([shutil.which("pwsh"),"-NoProfile","-File",Path(__file__).with_name("r014_images.ps1"),
                    "-Directory",inputs],check=True)
    tasks=[]
    for name in CASES:
        filename=uuid4().hex+".png"
        (inputs/(name+".png")).rename(inputs/filename)
        tasks.append(dict(audit_unit_id=uuid4().hex,sample_id=uuid4().hex,rule_id="R014",rule_version="3.0",
                          review_date="2026-01-01",metadata={},materials=[dict(material_id=uuid4().hex,
                          relative_path=filename,page_index=1,role="package_photos",media_type="image/png")]))
    write_lines(inputs/"tasks.jsonl",tasks)
    for (name,expected),entry in zip(CASES.items(),infer(synth),strict=True):
        assert (entry["field"].get("value"),entry["label"],entry["reason_code"])==expected,(name,entry)
        if name!="adjacent":
            assert "bbox" in entry["field"]["source"]
    if public:
        origin=official/"03_公开开发集/inputs"
        inputs=root/"public/inputs"
        inputs.mkdir(parents=True)
        lines=[l for l in (origin/"audit_inputs.jsonl").read_bytes().splitlines() if json.loads(l)["rule_id"]=="R014"]
        assert len(lines)==4
        for t in map(json.loads,lines):
            validate_semantics("input",t)
            for m in t["materials"]:
                p=(origin/m["relative_path"]).resolve()
                assert p.is_relative_to(origin.resolve())
                dst=inputs/m["relative_path"]
                dst.parent.mkdir(parents=True,exist_ok=True)
                shutil.copyfile(p,dst)
        (inputs/"tasks.jsonl").write_bytes(b"\n".join(lines)+b"\n")
        infer(root/"public")


def test_image_controls(tmp_path):
    run(tmp_path/"release")


def test_general_normalization_and_calendar():
    assert classify(" ２００００２２９－００１ ")[0]=="pass"
    for value in ("20240229–007","20240229-0 07","20240229007","20240229/007"):
        assert classify(value)[1]=="batch_structure"
    for value in ("00000229-007","21000229-007","20240431-001"):
        assert classify(value)[1]=="batch_date_invalid"


if __name__=="__main__":
    parser=argparse.ArgumentParser()
    parser.add_argument("directory",type=Path)
    parser.add_argument("--public",action="store_true")
    args=parser.parse_args()
    run(args.directory.resolve(),args.public)
