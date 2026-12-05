"""Reproduce R035 with generated PNGs and, explicitly, the four public inputs."""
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


EXPECTED = {
    "zh": ("中文","pass","language_sentences_present"),
    "en": ("英文","pass","language_sentences_present"),
    "both": ("双语","pass","language_sentences_present"),
    "missing-en": ("双语","reject","language_sentence_missing"),
    "case": ("英文","reject","language_sentence_missing"),
    "letter": ("英文","reject","language_sentence_missing"),
    "spacing": ("英文","reject","language_sentence_missing"),
    "noise": ("英文","reject","language_sentence_missing"),
    "masked": ("英文","ambiguous","language_text_unconfirmed"),
    "split": ("英文","ambiguous","language_text_unconfirmed"),
    "unknown-mode": (None,"ambiguous","language_mode_unknown"),
    "invalid-mode": ("English","ambiguous","language_mode_unknown"),
}


def run(root, public=False):
    root.mkdir(parents=True)
    trust=root/"trust"
    trust.mkdir()
    config=trust/"config.json"
    config.write_text("{}","utf8")
    rules=trust/"rules.jsonl"
    records=map(json.loads,(official_root()/RULE_FILES["R035"]).read_bytes().splitlines())
    write_lines(rules,[next(r for r in records if (r["rule_id"],r["version"])==("R035","3.0"))])

    def invoke(*args,receipt=None):
        with (root/"commands.jsonl").open("a",encoding="utf8") as stream:
            stream.write(json.dumps(dict(args=list(map(str,args)),receipt=str(receipt) if receipt else None))+"\n")
        return cli(*args,receipt=receipt)

    artifact=root/"build"
    built=invoke("build","--rules",rules,"--config",config,"--out",artifact)
    receipt=trust/"build.json"
    receipt.write_text(json.dumps(built),"utf8")
    loaded=invoke("load","--artifacts",artifact,"--config",config,"--root-sha256",built["root_sha256"],
                  "--rule-id","R035","--rule-version","3.0")
    assert loaded["executor_id"]=="rulepilot.r035.3.0"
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
        assert {"app.cli.r035","app.rules.r035"} <= trace["loaded_modules"].keys()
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
            refs=[page["source"],*(reading["source"] for reading in page["readings"])]
            for ref in filter(None,refs):
                assert (ref["material_id"],ref["page_index"])==(m["material_id"],m["page_index"])
                assert any(all(item.get(k)==v for k,v in ref.items()) for item in row["evidence"])
            assert row["applicability"]==("unknown" if row["reason_code"]=="language_mode_unknown" else "applicable")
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
    subprocess.run([shutil.which("pwsh"),"-NoProfile","-File",Path(__file__).with_name("r035_images.ps1"),
                    "-Directory",images],check=True)
    tasks=[]
    for name in EXPECTED:
        file=uuid4().hex+".png"
        (images/(name+".png")).rename(images/file)
        tasks.append(dict(audit_unit_id=uuid4().hex,sample_id=uuid4().hex,rule_id="R035",rule_version="3.0",
                          review_date="2026-01-01",metadata={"language_mode":EXPECTED[name][0]} if EXPECTED[name][0] else {},materials=[dict(material_id=uuid4().hex,
                          page_index=1,role="instruction_photos" if name=="en" else "package_photos",relative_path=file,media_type="image/png")]))
    write_lines(images/"tasks.jsonl",tasks)
    for (name,expected),e in zip(EXPECTED.items(),infer(synth),strict=True):
        assert (e["label"],e["reason_code"])==expected[1:],(name,e)
        observed=[r["text"] for r in e["facts"]["readings"]]
        if name=="case":
            assert observed==["keep dry"]
        if name=="both":
            assert set(observed)=={"Keep dry","保持干燥"}
        if name=="masked":
            assert not e["facts"]["complete"] and "Keep dry" not in observed
        if name=="noise":
            assert observed==["STORE COOL"]
    if public:
        origin=official_root()/"03_公开开发集/inputs"
        inputs=root/"public/inputs"
        inputs.mkdir(parents=True)
        lines=[l for l in (origin/"audit_inputs.jsonl").read_bytes().splitlines() if json.loads(l)["rule_id"]=="R035"]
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


def test_language_sentences(tmp_path):
    run(tmp_path/"release")


if __name__=="__main__":
    parser=argparse.ArgumentParser()
    parser.add_argument("directory",type=Path)
    parser.add_argument("--public",action="store_true")
    args=parser.parse_args()
    run(args.directory.resolve(),args.public)
