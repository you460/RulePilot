"""Run interleaved R001/R004 tasks in one mixed release against generated PNGs."""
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


# Each material is (image scene, declared source, declared face).
F = photo("whole","front")
SIDE = photo("side","back")
FACE_CASES = [
    ("four-borders",True,[F],"pass","front_complete"),
    ("left-cut",True,[photo("crop","front")],"reject","front_cut"),
    ("top-cut",True,[photo("top-cut","front")],"reject","front_cut"),
    ("covered-border",True,[photo("edge-mask","front")],"ambiguous","front_unconfirmed"),
    ("covered-words",True,[photo("text-mask","front")],"pass","front_complete"),
    ("no-main-view",True,[SIDE],"reject","front_missing"),
    ("design-and-side",True,[source("whole","design"),SIDE],"reject","front_missing"),
    ("front-and-side",True,[SIDE,F],"pass","front_complete"),
    ("unknown-source",True,[source("whole","unknown")],"ambiguous","front_unconfirmed"),
    ("unclear-view",True,[photo("unidentified")],"ambiguous","front_unconfirmed"),
    ("conflicting-view",True,[photo("whole","back")],"ambiguous","front_unconfirmed"),
    ("no-package",False,[SIDE],"pass","rule_not_applicable"),
    ("unknown-package",None,[F],"ambiguous","condition_unknown"),
]
SOURCE_CASES = [
    ("connected",True,[photo("linked")],"pass","same_frame_connection"),
    ("connected-product",True,[photo("linked-product")],"pass","same_frame_connection"),
    ("detached",True,[photo("separate")],"reject","same_frame_missing"),
    ("hidden-connection",True,[photo("masked-link")],"ambiguous","connection_unconfirmed"),
    ("tag-only",True,[photo("tag-alone")],"reject","same_frame_missing"),
    ("tight-tag-crop",True,[photo("tag-close")],"ambiguous","connection_unconfirmed"),
    ("three-separate-pages",True,[photo("object-alone"),photo("connector-alone"),photo("tag-alone")],"reject","same_frame_missing"),
    ("one-complete-frame",True,[photo("separate"),photo("linked")],"pass","same_frame_connection"),
    ("size-change",True,[photo("linked")],"pass","same_frame_connection"),
    ("tag-not-used",False,[photo("tag-alone")],"pass","rule_not_applicable"),
    ("tag-use-unknown",None,[photo("linked")],"ambiguous","condition_unknown"),
]
STATUS = {"whole":"complete","crop":"cut","top-cut":"cut","edge-mask":"unknown","text-mask":"complete",
          "side":"other","unidentified":"unknown","linked":"linked","linked-product":"linked","separate":"detached",
          "masked-link":"unknown","tag-alone":"tag_only","object-alone":"object_only","tag-close":"unknown",
          "connector-alone":"connector_only"}


def run(root):
    root = root.resolve()
    root.mkdir(parents=True)
    inputs,out,trust = (root/name for name in ("inputs","out","trust"))
    for folder in (inputs,out,trust):
        folder.mkdir()
    subprocess.run([shutil.which("pwsh"),"-NoProfile","-File",
                    Path(__file__).with_name("f01_boundary.ps1"),"-Directory",inputs],check=True)
    cases = []
    for i in range(max(len(FACE_CASES),len(SOURCE_CASES))):
        for rule, group in (("R001", FACE_CASES),("R004", SOURCE_CASES)):
            if i < len(group):
                cases.append((rule,*group[i]))
    tasks = []
    for rule, name, trigger, materials, _, _ in cases:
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
        key = "has_outer_package" if rule=="R001" else "uses_tag"
        meta["scenario"] = {key:trigger} if trigger is not None else {}
        if rule=="R004":
            meta["package_longest_edge_mm"] = 900 if name=="size-change" else 15
        task = dict(rule_id=rule,rule_version="3.0",audit_unit_id=uuid4().hex,sample_id=uuid4().hex,
                    review_date="2026-01-01",metadata=meta,materials=pages)
        validate_semantics("input",task)
        tasks.append(task)
    src = inputs/"tasks.jsonl"
    write_lines(src,tasks)
    rules,config = trust/"rules.jsonl",trust/"config.json"
    ids = {"R001","R004"}
    records = map(json.loads,(official_root()/RULE_FILES["R001"]).read_bytes().splitlines())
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
    assert {"app.rules.r004","app.rules.r001","app.cli.f01_boundary"} <= trace["loaded_modules"].keys()
    assert summary["errors"]==summary["missing"]==0
    entries=[]
    image_hashes={}
    for case,task,row,rec in zip(cases,tasks,map(json.loads,preds.read_bytes().splitlines()),trace["records"],strict=True):
        rule,name,trigger,materials,label,code=case
        validate_semantics("output",row,task=task,expected_artifact_version=versions[rule])
        assert row["execution_status"]=="completed" and row["trace_id"]==rec["trace_id"]
        applicability="unknown" if trigger is None else "applicable" if trigger else "not_applicable"
        assert (row["applicability"],row["label"],row["reason_code"])==(applicability,label,code),(name,row)
        assert rec["boundary_context"]=={k:task["metadata"][k] for k in ("scenario","material_context")}
        inspected = list(zip(materials,task["materials"],strict=True)) if trigger is True else []
        if trigger is not True:
            assert rec["facts"] == rec["observations"] == row["evidence"] == []
        for ((img,_,_),m),obs,v in zip(inspected,rec["observations"],rec["facts"],strict=True):
            sha=digest((inputs/m["relative_path"]).read_bytes())
            assert obs["material"]==m and obs["sha256"]==image_hashes.setdefault(img,sha)==sha
            assert v["status"]==STATUS[img],(img,v)
            for ref in [v["source"],*v["regions"].values()]:
                assert (ref["material_id"],ref["page_index"])==(m["material_id"],1)
                assert any(all(ev.get(k)==val for k,val in ref.items()) for ev in row["evidence"])
            if v["status"]=="complete":
                assert all(obs["boundary_checks"].values()) and len(obs["boundary_checks"])==4
            if v["status"]=="linked":
                assert {"tag","object","连接区"} <= v["regions"].keys()
                assert obs["connection"]["basis"]=="continuous_stroke_touches_both_frames"
            if img=="masked-link":
                assert "遮挡" in v["regions"]
            if img=="edge-mask":
                assert "待核边界_left" in v["regions"]
            if img in ("crop","top-cut"):
                assert "裁切处" in v["regions"]
        entries.append(dict(rule=rule,case=name,unit=row["audit_unit_id"],label=label,reason_code=code,trace_id=row["trace_id"]))
    files=[src,rules,config,receipt,trust/"R001-load.json",trust/"R004-load.json",artifact/"artifact_manifest.json",preds,tracefile]
    seal=dict(versions=versions,root_sha256=built["root_sha256"],run=summary,a1_validated=len(entries),cases=entries,
              labels={rule:dict(Counter(e["label"] for e in entries if e["rule"]==rule)) for rule in sorted(ids)},
              png_sha256=image_hashes,hashes={str(p.relative_to(root)):digest(p.read_bytes()) for p in files})
    (out/"seal.json").write_text(json.dumps(seal,ensure_ascii=False,indent=2),encoding="utf8")


def test_boundary_and_tag(tmp_path):
    run(tmp_path/"release")


if __name__=="__main__":
    run(Path(sys.argv[1]))
