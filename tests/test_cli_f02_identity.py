"""Interleave three identity rules in one verified synthetic PNG batch."""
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


def sale(n=2, independent=True):
    return dict(declared_quantity=n,scenario={} if independent is None else {"independent_sale":independent})


def model(value):
    return {} if value is None else dict(declared_model=value)


OLD = dict(old_model="k-72",declared_model="B84")
CASES = {
    "R009":[
        ("distinct",sale(),["item-b","item-a"],"pass","serials_unique"),
        ("different-items-same-number",sale(),["item-a","item-b-same"],"reject","serial_repeated"),
        ("same-image-twice",sale(),["item-a","item-a"],"ambiguous","serial_unconfirmed"),
        ("extra-view",sale(),["item-a","item-a-again","item-b"],"pass","serials_unique"),
        ("conflicting-image-id",sale(),["item-a",("item-a","B")],"ambiguous","item_binding_conflict"),
        ("blank",sale(),["item-a","item-b-blank"],"reject","serial_missing"),
        ("covered",sale(),["item-a","item-b-mask"],"ambiguous","serial_unconfirmed"),
        ("identity-missing",sale(),["item-a",("item-b",None)],"ambiguous","serial_unconfirmed"),
        ("not-independent",sale(independent=False),["item-a"],"pass","rule_not_applicable"),
        ("single-item",sale(1,None),["item-a"],"pass","rule_not_applicable"),
        ("unknown-sale",sale(independent=None),["item-a"],"ambiguous","sale_condition_unknown"),
    ],
    "R011":[
        ("forward",OLD,["pack-old","forward"],"pass","replacement_confirmed"),
        ("co-listed",OLD,["pack-old","list"],"reject","models_listed_only"),
        ("reverse",OLD,["reverse","pack-old"],"reject","replacement_reversed"),
        ("one-to-many",OLD,["pack-old","multiple"],"reject","replacement_not_unique"),
        ("ambiguous-wording",OLD,["pack-old","undirected"],"ambiguous","replacement_unconfirmed"),
        ("obscured-direction",OLD,["pack-old","covered"],"ambiguous","replacement_unconfirmed"),
        ("incomplete-proof",dict(OLD,expected_page_count=2),["pack-old","forward"],"ambiguous","replacement_unconfirmed"),
        ("no-proof",OLD,["pack-old"],"reject","replacement_missing"),
        ("new-on-package",OLD,["pack-new","reverse"],"pass","rule_not_applicable"),
        ("unknown-pack",OLD,["pack-capped","forward"],"ambiguous","old_model_use_unknown"),
        ("no-old-declaration",model("B84"),["pack-old","forward"],"ambiguous","old_model_use_unknown"),
    ],
    "R012":[
        ("numeric-zero",model("x-0"),["pack-zero"],"pass","characters_match"),
        ("numeric-one",model("X1"),["pack-one"],"pass","characters_match"),
        ("letter-oh",model("X0"),["pack-oh"],"reject","character_mismatch"),
        ("letter-eye",model("X1"),["pack-eye"],"reject","character_mismatch"),
        ("digit-on-package",model("XO"),["pack-zero"],"reject","character_mismatch"),
        ("unclear-zero",model("X0"),["pack-blur"],"ambiguous","glyph_unconfirmed"),
        ("same-unclear-other-declaration",model("X1"),["pack-blur"],"ambiguous","glyph_unconfirmed"),
        ("opaque",model("X1"),["pack-capped"],"ambiguous","glyph_unconfirmed"),
        ("no-zero-or-one",model("B84"),["pack-new"],"pass","rule_not_applicable"),
        ("unknown-trigger",model("XO"),["pack-blur"],"ambiguous","digit_condition_unknown"),
    ],
}


def run(root):
    root=root.resolve()
    root.mkdir(parents=True)
    inputs,out,trust=(root/n for n in ("inputs","out","trust"))
    for folder in (inputs,out,trust):
        folder.mkdir()
    subprocess.run([shutil.which("pwsh"),"-NoProfile","-File",Path(__file__).with_name("f02_identity.ps1"),
                    "-Directory",inputs],check=True)
    cases=[(rule,*group[i]) for i in range(max(map(len,CASES.values())))
           for rule,group in CASES.items() if i<len(group)]
    tasks=[]
    for rule,name,metadata,photos,label,code in cases:
        pages=[]
        ctx={}
        for entry in photos:
            img=entry if isinstance(entry,str) else entry[0]
            mid=uuid4().hex
            filename=uuid4().hex+".png"
            shutil.copyfile(inputs/(img+".png"),inputs/filename)
            role="product_photos" if img.startswith("item-") else "package_photos" if img.startswith("pack-") else "certificate_pages"
            page=dict(material_id=mid,page_index=1,role=role,media_type="image/png",relative_path=filename)
            ctx[mid]={"source_type":"photo"}
            if role=="product_photos":
                item=img.split("-")[1].upper() if isinstance(entry,str) else entry[1]
                if item:
                    ctx[mid]["component_id"]=item
            if role=="certificate_pages":
                ctx[mid]["document_id"]="DOC"
            pages.append(page)
        t=dict(rule_id=rule,rule_version="3.0",audit_unit_id=uuid4().hex,sample_id=uuid4().hex,
               review_date="2026-01-01",metadata=dict(metadata,material_context=ctx),materials=pages)
        validate_semantics("input",t)
        tasks.append(t)
    src=inputs/"tasks.jsonl"
    write_lines(src,tasks)
    def invoke(*args,receipt=None):
        with (root/"commands.jsonl").open("a",encoding="utf8") as stream:
            print(json.dumps(dict(args=list(map(str,args)),receipt=str(receipt) if receipt else None)),file=stream)
        return cli(*args,receipt=receipt)
    rules,config=trust/"rules.jsonl",trust/"config.json"
    records=map(json.loads,(official_root()/RULE_FILES["R009"]).read_bytes().splitlines())
    write_lines(rules,[r for r in records if r["rule_id"] in CASES and r["version"]=="3.0"])
    config.write_text("{}",encoding="utf8")
    artifact=root/"build"
    built=invoke("build","--rules",rules,"--config",config,"--out",artifact)
    receipt=trust/"build.json"
    receipt.write_text(json.dumps(built),encoding="utf8")
    versions={}
    for rule in CASES:
        loaded=invoke("load","--artifacts",artifact,"--config",config,"--root-sha256",built["root_sha256"],
                      "--rule-id",rule,"--rule-version","3.0")
        assert loaded["executor_id"]=="rulepilot."+rule.lower()+".3.0"
        versions[rule]=loaded["artifact_version"]
        (trust/(rule+"-load.json")).write_text(json.dumps(loaded),encoding="utf8")
    assert len(set(versions.values()))==3
    preds=out/"predictions.jsonl"
    summary=invoke("infer","--input",src,"--artifacts",artifact,"--out",preds,receipt=receipt)
    tracefile=Path(summary["trace"])
    trace=json.loads(tracefile.read_bytes())
    assert trace["root_sha256"]==built["root_sha256"]
    assert {"app.cli.f02_identity",*("app.rules."+r.lower() for r in CASES)} <= trace["loaded_modules"].keys()
    assert summary["errors"]==summary["missing"]==0
    entries=[]
    hashes={}
    for case,t,row,rec in zip(cases,tasks,map(json.loads,preds.read_bytes().splitlines()),trace["records"],strict=True):
        rule,name,meta,photos,label,code=case
        validate_semantics("output",row,task=t,expected_artifact_version=versions[rule])
        assert row["execution_status"]=="completed" and row["trace_id"]==rec["trace_id"]
        app="not_applicable" if code=="rule_not_applicable" else "unknown" if code in (
            "old_model_use_unknown","sale_condition_unknown","digit_condition_unknown") else "applicable"
        assert (row["applicability"],row["label"],row["reason_code"])==(app,label,code),(name,row)
        assert rec["identity_context"]==t["metadata"]
        inspected=list(zip(photos,t["materials"],strict=True)) if rule!="R009" or app=="applicable" else []
        for (entry,m),fact,obs in zip(inspected,rec["facts"],rec["observations"],strict=True):
            img=entry if isinstance(entry,str) else entry[0]
            sha=digest((inputs/m["relative_path"]).read_bytes())
            assert m==obs["material"] and sha==obs["sha256"]==fact["sha256"]==hashes.setdefault(img,sha)
            for ref in [fact["source"],*fact["regions"]]:
                assert (ref["material_id"],ref["page_index"])==(m["material_id"],1)
                assert any(all(ev.get(k)==v for k,v in ref.items()) for ev in row["evidence"])
            if img=="pack-blur":
                assert fact.get("value") is None and obs["glyph_reads"][-1]["glyph_boxes_px"]
            if img in ("pack-eye","pack-oh","pack-zero","pack-one"):
                assert fact["value"]=={"pack-eye":"XI","pack-oh":"XO","pack-zero":"X0","pack-one":"X1"}[img]
            if img=="forward":
                assert fact["pairs"]==[["K72","B84"]] and fact["complete"]
        entries.append(dict(rule=rule,case=name,unit=row["audit_unit_id"],label=row["label"],
                            reason_code=row["reason_code"],applicability=row["applicability"],trace_id=row["trace_id"]))
    files=[src,rules,config,receipt,*(trust/(r+"-load.json") for r in CASES),artifact/"artifact_manifest.json",preds,tracefile]
    seal=dict(versions=versions,root_sha256=built["root_sha256"],run=summary,a1_validated=len(entries),cases=entries,
              labels={r:dict(Counter(e["label"] for e in entries if e["rule"]==r)) for r in CASES},
              png_sha256=hashes,hashes={str(p.relative_to(root)):digest(p.read_bytes()) for p in files})
    (out/"seal.json").write_text(json.dumps(seal,ensure_ascii=False,indent=2),encoding="utf8")


def test_mixed_identity(tmp_path):
    run(tmp_path/"release")


if __name__=="__main__":
    run(Path(sys.argv[1]))
