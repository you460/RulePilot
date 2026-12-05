"""Reproduce R048 with generated PNGs and, explicitly, the four public inputs."""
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


# image, review date, withdrawal date, expected label and reason
SCENES = [
    ("readable","2032-03-03","2032-03-04","pass","within_validity"),
    ("readable","2032-03-04","2032-03-04","reject","withdrawn_at_review"),
    ("readable","2032-03-05","2032-03-04","reject","withdrawn_at_review"),
    ("readable","2032-03-08","2032-03-10","reject","outside_validity"),
    ("readable","2032-02-28","2032-03-10","pass","within_validity"),
    ("readable","2032-03-07","2032-03-10","pass","within_validity"),
    ("readable","2032-02-27","2032-03-10","reject","outside_validity"),
    ("readable","2032-03-04","2031-12-14","ambiguous","withdrawal_before_issue"),
    ("masked-issue","2032-03-04","2032-03-04","ambiguous","issue_date_unconfirmed"),
    ("masked-end","2032-03-03","2032-03-04","ambiguous","validity_unconfirmed"),
    ("masked-end","2032-03-04","2032-03-04","reject","withdrawn_at_review"),
    ("distractor","2032-03-04","2032-03-04","ambiguous","issue_date_unconfirmed"),
    ("bad-date","2032-03-03","2032-03-04","ambiguous","validity_unconfirmed"),
    ("reversed","2032-03-03","2032-03-04","ambiguous","validity_unconfirmed"),
    ("readable","2032-03-04","2032-02-30","ambiguous","withdrawal_date_unconfirmed"),
    ("readable","2032-03-04",None,"ambiguous","withdrawal_date_unconfirmed"),
    ("readable","2032-03-04","","ambiguous","withdrawal_date_unconfirmed"),
]


def run(root, public=False):
    root.mkdir(parents=True)
    trust=root/"trust"
    trust.mkdir()
    config=trust/"config.json"
    config.write_text("{}","utf8")
    rules=trust/"rules.jsonl"
    records=map(json.loads,(official_root()/RULE_FILES["R048"]).read_bytes().splitlines())
    write_lines(rules,[next(r for r in records if (r["rule_id"],r["version"])==("R048","3.0"))])

    def invoke(*args,receipt=None):
        with (root/"commands.jsonl").open("a",encoding="utf8") as stream:
            stream.write(json.dumps(dict(args=list(map(str,args)),receipt=str(receipt) if receipt else None))+"\n")
        return cli(*args,receipt=receipt)

    artifact=root/"build"
    built=invoke("build","--rules",rules,"--config",config,"--out",artifact)
    receipt=trust/"build.json"
    receipt.write_text(json.dumps(built),"utf8")
    loaded=invoke("load","--artifacts",artifact,"--config",config,"--root-sha256",built["root_sha256"],
                  "--rule-id","R048","--rule-version","3.0")
    assert loaded["executor_id"]=="rulepilot.r048.3.0"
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
        assert {"app.cli.r048","app.rules.r048"} <= trace["loaded_modules"].keys()
        assert trace["root_sha256"]==built["root_sha256"]
        entries=[]
        for t,line,record in zip(map(json.loads,src.read_bytes().splitlines()),predictions.read_bytes().splitlines(),
                                 trace["records"],strict=True):
            row=json.loads(line)
            validate_semantics("output",row,task=t,expected_artifact_version=loaded["artifact_version"])
            assert row["execution_status"]=="completed" and row["trace_id"]==record["trace_id"]
            m,=t["materials"]
            page,=record["facts"]
            obs,=record["observations"]
            assert digest((inputs/m["relative_path"]).read_bytes())==obs["sha256"]
            refs=[page["source"],*(f["source"] for f in page["fields"])]
            assert record["date_context"]=={"review_date":t["review_date"],"metadata.withdrawal_date":t["metadata"].get("withdrawal_date")}
            assert all(ref["bbox"] for ref in refs)
            for ref in filter(None,refs):
                assert (ref["material_id"],ref["page_index"])==(m["material_id"],m["page_index"])
                assert any(all(item.get(k)==v for k,v in ref.items()) for item in row["evidence"])
            assert row["applicability"]==("unknown" if row["reason_code"]=="withdrawal_date_unconfirmed" else "applicable")
            entries.append(dict(unit=t["audit_unit_id"],label=row["label"],reason_code=row["reason_code"],
                                material=m,sha256=obs["sha256"],facts=page,trace_id=row["trace_id"],
                                prediction_sha256=digest(line)))
        files=[rules,config,receipt,trust/"load.json",artifact/"artifact_manifest.json",src,predictions,trace_file]
        seal=dict(loaded=loaded,run=summary,a1_validated=len(entries),entries=entries,
                  hashes={str(p.relative_to(root)):digest(p.read_bytes()) for p in files})
        (out/"seal.json").write_text(json.dumps(seal,ensure_ascii=False,indent=2),"utf8")
        assert summary["errors"]==summary["missing"]==0
        return entries

    synth=root/"synthetic"
    images=synth/"inputs"
    images.mkdir(parents=True)
    subprocess.run([shutil.which("pwsh"),"-NoProfile","-File",Path(__file__).with_name("r048_images.ps1"),
                    "-Directory",images],check=True)
    tasks=[]
    for image,review,withdrawal,_,_ in SCENES:
        filename=uuid4().hex+".png"
        shutil.copyfile(images/(image+".png"),images/filename)
        # Cover both an omitted metadata key and explicit null.
        metadata={} if withdrawal=="" else {"withdrawal_date":withdrawal}
        tasks.append(dict(audit_unit_id=uuid4().hex,sample_id=uuid4().hex,rule_id="R048",rule_version="3.0",
                          review_date=review,metadata=metadata,materials=[dict(material_id=uuid4().hex,
                          page_index=1,role="certificate_pages",relative_path=filename,media_type="image/png")]))
    write_lines(images/"tasks.jsonl",tasks)
    for scene,entry in zip(SCENES,infer(synth),strict=True):
        assert (entry["label"],entry["reason_code"])==scene[3:],(scene,entry)
        fields={f["name"]:f.get("value") for f in entry["facts"]["fields"]}
        if scene[0]=="readable":
            assert fields=={"签发日":"2031-12-15","有效起始日":"2032-02-28","有效截止日":"2032-03-07"}
        if scene[0]=="distractor":
            assert "签发日" not in fields
    if public:
        origin=official_root()/"03_公开开发集/inputs"
        inputs=root/"public/inputs"
        inputs.mkdir(parents=True)
        lines=[l for l in (origin/"audit_inputs.jsonl").read_bytes().splitlines() if json.loads(l)["rule_id"]=="R048"]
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


def test_withdrawal_dates(tmp_path):
    run(tmp_path/"release")


if __name__=="__main__":
    parser=argparse.ArgumentParser()
    parser.add_argument("directory",type=Path)
    parser.add_argument("--public",action="store_true")
    args=parser.parse_args()
    run(args.directory.resolve(),args.public)
