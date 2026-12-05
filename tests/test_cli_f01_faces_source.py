"""Run interleaved R002/R006 tasks in one mixed release against generated PNGs."""
from collections import Counter
import json
from pathlib import Path
import shutil
import subprocess
import sys
from uuid import uuid4

from test_b001_evidence import cli, official_root, validate_semantics
from test_cli_r007 import write_lines
from test_cli_r010 import digest
from app.cli.official import RULE_FILES


def photo(name, face=None):
    return name, "photo", face


def source(name, kind):
    return name, kind, None


FRONT = ["front"]
BOTH = ["front","back"]
F = photo("front","front")
B = photo("back","back")
FACE_CASES = [
    ("unordered", BOTH, [B,F], "pass","faces_covered"),
    ("double", BOTH, [photo("double","front")], "pass","faces_covered"),
    ("duplicate-front", BOTH, [F,F], "reject","face_missing"),
    ("only-front", BOTH, [F], "reject","face_missing"),
    ("hidden-model", FRONT, [photo("hidden-model","front")], "pass","faces_covered"),
    ("hidden-face", BOTH, [F,photo("hidden-face","back")], "ambiguous","face_unconfirmed"),
    ("wrong-identity", FRONT, [photo("back","front")], "ambiguous","face_unconfirmed"),
    ("unknown-identity", FRONT, [photo("unknown")], "ambiguous","face_unconfirmed"),
    ("unrelated-product", BOTH, [F,photo("product")], "reject","face_missing"),
    ("design-back", BOTH, [F,source("back","design")], "reject","face_missing"),
    ("unknown-back", BOTH, [F,source("back","unknown")], "ambiguous","face_unconfirmed"),
    ("undeclared-faces", None, [F], "ambiguous","required_faces_unknown"),
]
SOURCE_CASES = [
    ("both-fields",None,[photo("both")],"pass","field_photo_confirmed"),
    ("batch-photo",None,[photo("batch")],"pass","field_photo_confirmed"),
    ("batch-design",None,[source("batch","design")],"reject","nonphoto_only"),
    ("batch-render",None,[source("batch","render")],"reject","nonphoto_only"),
    ("batch-unknown",None,[source("batch","unknown")],"ambiguous","source_unknown"),
    ("missing-source",None,[source("batch",None)],"ambiguous","source_unknown"),
    ("same-field-mixed",None,[source("batch","design"),photo("batch")],"pass","field_photo_confirmed"),
    ("split-source",None,[photo("batch"),source("serial","design")],"reject","field_without_photo"),
    ("unrelated-photo",None,[photo("model"),source("batch","render")],"reject","field_without_photo"),
    ("unrelated-only",None,[photo("model")],"ambiguous","field_unconfirmed"),
    ("masked",None,[photo("masked")],"ambiguous","field_unconfirmed"),
    ("masked-with-design",None,[source("batch","design"),photo("masked")],"ambiguous","field_unconfirmed"),
    ("two-photos",None,[photo("serial"),photo("batch")],"pass","field_photo_confirmed"),
    ("only-nonphotos",None,[source("batch","render"),source("serial","design")],"reject","nonphoto_only"),
]


def run(root):
    root = root.resolve()
    root.mkdir(parents=True)
    inputs,out,trust = (root/name for name in ("inputs","out","trust"))
    for folder in (inputs,out,trust):
        folder.mkdir()
    subprocess.run([shutil.which("pwsh"),"-NoProfile","-File",
                    Path(__file__).with_name("f01_views.ps1"),"-Directory",inputs],check=True)
    cases = []
    for i in range(max(len(FACE_CASES),len(SOURCE_CASES))):
        for rule, group in (("R002", FACE_CASES),("R006", SOURCE_CASES)):
            if i < len(group):
                cases.append((rule,*group[i]))
    tasks = []
    for rule, _, required, materials, _, _ in cases:
        context = {}
        pages = []
        for img,kind,face in materials:
            mid = uuid4().hex
            filename = uuid4().hex+".png"
            shutil.copyfile(inputs/(img+".png"), inputs/filename)
            context[mid] = {}
            if face:
                context[mid]["face_id"] = face
            if kind:
                context[mid]["source_type"] = kind
            pages.append(dict(material_id=mid,page_index=1,relative_path=filename,media_type="image/png",
                              role="product_photos" if img=="product" else "package_photos"))
        meta = dict(material_context=context)
        if required:
            meta["required_faces"] = required
        task = dict(rule_id=rule,rule_version="3.0",audit_unit_id=uuid4().hex,sample_id=uuid4().hex,
                    review_date="2026-01-01",metadata=meta,materials=pages)
        validate_semantics("input",task)
        tasks.append(task)
    src = inputs/"tasks.jsonl"
    write_lines(src,tasks)
    rules,config = trust/"rules.jsonl",trust/"config.json"
    ids = {"R002","R006"}
    records = map(json.loads,(official_root()/RULE_FILES["R002"]).read_bytes().splitlines())
    write_lines(rules,[r for r in records if r["rule_id"] in ids and r["version"]=="3.0"])
    config.write_text("{}",encoding="utf8")
    def invoke(*args,receipt=None):
        with (root/"commands.jsonl").open("a",encoding="utf8") as stream:
            print(json.dumps(dict(args=list(map(str,args)),receipt=str(receipt) if receipt else None)),file=stream)
        return cli(*args,receipt=receipt)
    artifact=root/"build"
    built=invoke("build","--rules",rules,"--config",config,"--out",artifact)
    receipt=trust/"build.json"
    receipt.write_text(json.dumps(built),encoding="utf8")
    versions={}
    for rule in sorted(ids):
        loaded=invoke("load","--artifacts",artifact,"--config",config,"--root-sha256",built["root_sha256"],
                      "--rule-id",rule,"--rule-version","3.0")
        (trust/(rule+"-load.json")).write_text(json.dumps(loaded),encoding="utf8")
        assert loaded["executor_id"]=="rulepilot."+rule.lower()+".3.0"
        versions[rule]=loaded["artifact_version"]
    assert len(set(versions.values()))==2
    preds=out/"predictions.jsonl"
    summary=invoke("infer","--input",src,"--artifacts",artifact,"--out",preds,receipt=receipt)
    tracefile=Path(summary["trace"])
    trace=json.loads(tracefile.read_bytes())
    assert trace["root_sha256"]==built["root_sha256"]
    assert {"app.rules.r006","app.rules.r002","app.cli.f01_views"} <= trace["loaded_modules"].keys()
    assert summary["errors"]==summary["missing"]==0
    entries=[]
    image_hashes={}
    for case,task,row,rec in zip(cases,tasks,map(json.loads,preds.read_bytes().splitlines()),trace["records"],strict=True):
        rule,name,required,materials,label,code=case
        validate_semantics("output",row,task=task,expected_artifact_version=versions[rule])
        assert row["execution_status"]=="completed" and row["trace_id"]==rec["trace_id"]
        assert row["applicability"]=="applicable" and (row["label"],row["reason_code"])==(label,code),(name,row)
        assert rec["view_context"]==dict(required_faces=required,material_context=task["metadata"]["material_context"])
        for (img,_,_),m,obs,v in zip(materials,task["materials"],rec["observations"],rec["facts"],strict=True):
            sha=digest((inputs/m["relative_path"]).read_bytes())
            assert obs["material"]==m and obs["sha256"]==image_hashes.setdefault(img,sha)==sha
            for read in v["faces"]+v["fields"]:
                ref=read["source"]
                assert (ref["material_id"],ref["page_index"])==(m["material_id"],1) and "bbox" in ref
            if rule=="R006" and img in ("batch","serial","both"):
                expected={"批次号":"5728","序列号":"6832"}
                assert {r["key"]:r.get("value") for r in v["fields"]} == {
                    k:n for k,n in expected.items() if img=="both" or k==("批次号" if img=="batch" else "序列号")}
            if rule=="R002" and img=="double":
                assert {r["key"] for r in v["faces"]}==set(BOTH)
                assert len(set(tuple(r["source"]["bbox"]) for r in v["faces"]))==2
        entries.append(dict(rule=rule,case=name,unit=row["audit_unit_id"],label=label,reason_code=code,trace_id=row["trace_id"]))
    files=[src,rules,config,receipt,trust/"R002-load.json",trust/"R006-load.json",artifact/"artifact_manifest.json",preds,tracefile]
    seal=dict(versions=versions,root_sha256=built["root_sha256"],run=summary,a1_validated=len(entries),cases=entries,
              labels={rule:dict(Counter(e["label"] for e in entries if e["rule"]==rule)) for rule in sorted(ids)},
              png_sha256=image_hashes,hashes={str(p.relative_to(root)):digest(p.read_bytes()) for p in files})
    (out/"seal.json").write_text(json.dumps(seal,ensure_ascii=False,indent=2),encoding="utf8")


def test_mixed_face_and_source(tmp_path):
    run(tmp_path/"release")


if __name__=="__main__":
    run(Path(sys.argv[1]))
