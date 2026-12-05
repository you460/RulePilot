"""Reproduce R041 with generated PNGs and, explicitly, the four public inputs."""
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


# Each tuple identifies a generated image and its role from metadata.
SCENES = [
    ("equal", [("grams","back"),("kilos","front")], "pass","within_weight_tolerance"),
    ("boundary", [("boundary","front"),("grams","back")], "pass","within_weight_tolerance"),
    ("over", [("over","front"),("grams","back")], "reject","weight_difference_exceeded"),
    ("zero", [("zero","front"),("grams","back")], "reject","nonpositive_weight"),
    ("negative", [("negative","front"),("grams","back")], "reject","nonpositive_weight"),
    ("missing", [("kilos","front")], "ambiguous","weight_pair_unconfirmed"),
    ("masked", [("masked","back"),("kilos","front")], "ambiguous","weight_pair_unconfirmed"),
    ("other-field", [("other","back"),("kilos","front")], "ambiguous","weight_pair_unconfirmed"),
    ("same-side", [("kilos","front"),("boundary","front")], "ambiguous","weight_pair_unconfirmed"),
    ("conflict", [("kilos","back"),("grams","front")], "ambiguous","weight_pair_unconfirmed"),
    ("unknown-unit", [("kilos","front"),("unknown-unit","back")], "ambiguous","weight_pair_unconfirmed"),
]


def run(root, public=False):
    root.mkdir(parents=True)
    trust=root/"trust"
    trust.mkdir()
    config=trust/"config.json"
    config.write_text("{}","utf8")
    rules=trust/"rules.jsonl"
    records=map(json.loads,(official_root()/RULE_FILES["R041"]).read_bytes().splitlines())
    write_lines(rules,[next(r for r in records if (r["rule_id"],r["version"])==("R041","3.0"))])

    def invoke(*args,receipt=None):
        with (root/"commands.jsonl").open("a",encoding="utf8") as stream:
            stream.write(json.dumps(dict(args=list(map(str,args)),receipt=str(receipt) if receipt else None))+"\n")
        return cli(*args,receipt=receipt)

    artifact=root/"build"
    built=invoke("build","--rules",rules,"--config",config,"--out",artifact)
    receipt=trust/"build.json"
    receipt.write_text(json.dumps(built),"utf8")
    loaded=invoke("load","--artifacts",artifact,"--config",config,"--root-sha256",built["root_sha256"],
                  "--rule-id","R041","--rule-version","3.0")
    assert loaded["executor_id"]=="rulepilot.r041.3.0"
    (trust/"load.json").write_text(json.dumps(loaded),"utf8")

    def infer(folder):
        inputs=folder/"inputs"
        src=inputs/"tasks.jsonl"
        out=folder/"out"
        out.mkdir()
        predictions=out/"predictions.jsonl"
        summary=invoke("infer","--input",src,"--artifacts",artifact,"--out",predictions,receipt=receipt)
        trace_file=Path(summary["trace"])
        trace=json.loads(trace_file.read_bytes())
        assert {"app.cli.r041","app.rules.r041"} <= trace["loaded_modules"].keys()
        assert trace["root_sha256"]==built["root_sha256"]
        entries=[]
        for t,line,record in zip(map(json.loads,src.read_bytes().splitlines()),predictions.read_bytes().splitlines(),
                                 trace["records"],strict=True):
            row=json.loads(line)
            validate_semantics("output",row,task=t,expected_artifact_version=loaded["artifact_version"])
            assert row["execution_status"]=="completed" and row["trace_id"]==record["trace_id"]
            materials=[]
            for m,page,obs in zip(t["materials"],record["facts"],record["observations"],strict=True):
                assert digest((inputs/m["relative_path"]).read_bytes()) == obs["sha256"]
                assert all(page["source"][k]==m[k] for k in ("material_id","page_index"))
                ref=page.get("field") or page["source"]
                assert any(all(ev.get(k)==v for k,v in ref.items()) for ev in row["evidence"])
                if page.get("number") is not None:
                    assert ref["bbox"] and obs["raw"] and obs["numeric_and_unit_px"] and obs["crop_attempts"]
                materials.append(dict(material=m,sha256=obs["sha256"],facts=page))
            entries.append(dict(unit=t["audit_unit_id"],label=row["label"],reason_code=row["reason_code"],
                                materials=materials,trace_id=row["trace_id"],prediction_sha256=digest(line)))
        files=[rules,config,receipt,trust/"load.json",artifact/"artifact_manifest.json",src,predictions,trace_file]
        seal=dict(loaded=loaded,run=summary,a1_validated=len(entries),entries=entries,
                  hashes={str(p.relative_to(root)):digest(p.read_bytes()) for p in files})
        (out/"seal.json").write_text(json.dumps(seal,ensure_ascii=False,indent=2),"utf8")
        assert summary["errors"]==summary["missing"]==0
        return entries

    synth=root/"synthetic"
    images=synth/"inputs"
    images.mkdir(parents=True)
    subprocess.run([shutil.which("pwsh"),"-NoProfile","-File",Path(__file__).with_name("r041_images.ps1"),
                    "-Directory",images],check=True)
    tasks=[]
    for name,views,_,_ in SCENES:
        materials=[]
        context={}
        for image,side in views:
            mid=uuid4().hex
            filename=mid+".png"
            shutil.copyfile(images/(image+".png"),images/filename)
            materials.append(dict(material_id=mid,page_index=1,role="package_photos",relative_path=filename,media_type="image/png"))
            context[mid]=dict(face_id=side,is_standard_front_view=True)
        tasks.append(dict(audit_unit_id=uuid4().hex,sample_id=uuid4().hex,rule_id="R041",rule_version="3.0",
                          review_date="2026-01-01",metadata=dict(material_context=context),materials=materials))
    write_lines(images/"tasks.jsonl",tasks)
    for (name,_,label,code),entry in zip(SCENES,infer(synth),strict=True):
        assert (entry["label"],entry["reason_code"])==(label,code),(name,entry)
        if name in {"boundary","over"}:
            assert entry["materials"][0]["facts"]["number"]==("618.75" if name=="boundary" else "618.74")
    if public:
        origin=official_root()/"03_公开开发集/inputs"
        inputs=root/"public/inputs"
        inputs.mkdir(parents=True)
        lines=[l for l in (origin/"audit_inputs.jsonl").read_bytes().splitlines() if json.loads(l)["rule_id"]=="R041"]
        assert len(lines)==4
        for t in map(json.loads,lines):
            validate_semantics("input",t)
            for m in t["materials"]:
                source=(origin/m["relative_path"]).resolve()
                assert source.is_relative_to(origin.resolve())
                dest=inputs/m["relative_path"]
                dest.parent.mkdir(parents=True,exist_ok=True)
                shutil.copyfile(source,dest)
        (inputs/"tasks.jsonl").write_bytes(b"\n".join(lines)+b"\n")
        infer(root/"public")


def test_weight_faces(tmp_path):
    run(tmp_path/"release")


if __name__=="__main__":
    parser=argparse.ArgumentParser()
    parser.add_argument("directory",type=Path)
    parser.add_argument("--public",action="store_true")
    args=parser.parse_args()
    run(args.directory.resolve(),args.public)
