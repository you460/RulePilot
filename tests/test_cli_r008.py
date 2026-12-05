"""Offline R008 build/load/infer reproduction. Pass a new directory to retain all files."""
import json
import shutil
import subprocess
import sys
from pathlib import Path
from uuid import uuid4

from test_b001_evidence import cli, official_root, validate_semantics
from test_cli_r007 import write_lines
from app.cli.official import RULE_FILES


def first_run(folder):
    folder.mkdir(parents=True)
    inputs, trust, out = (folder/name for name in ("inputs","trust","out"))
    for directory in (inputs,trust,out):
        directory.mkdir()
    config = trust/"config.json"
    config.write_text("{}", "utf8")
    def draw(script):
        subprocess.run([shutil.which("pwsh"), "-NoProfile", "-File",
                        str(Path(__file__).with_name(script)), "-Directory", str(inputs)], check=True)

    def invoke(*args,receipt=None):
        with (folder/"commands.jsonl").open("a",encoding="utf8") as stream:
            stream.write(json.dumps(dict(args=list(map(str,args)), receipt=str(receipt) if receipt else None))+"\n")
        return cli(*args, receipt=receipt)

    draw("r008_images.ps1")
    names = {}
    for p in inputs.glob("*.png"):
        names[p.stem] = uuid4().hex+".png"
        p.rename(inputs/names[p.stem])

    draw("r007_images.ps1")
    names["clear"] = uuid4().hex+".png"
    (inputs/"clear.png").rename(inputs/names["clear"])

    def task(rule, image, meta):
        return dict(audit_unit_id=uuid4().hex,sample_id=uuid4().hex,rule_id=rule,rule_version="3.0",
                    review_date="2026-12-04",metadata=meta,materials=[dict(material_id=uuid4().hex,
                    relative_path=names[image],media_type="image/png",page_index=1,role="package_photos")])

    cases = [
        ("ordered",["KT735","XR402"],"pass","models_match"),
        ("reordered",["xr-402","KT735"],"pass","models_match"),
        ("ordered",["XR402","KT735","P99"],"reject","component_set_mismatch"),
        ("ordered",["XR402"],"reject","component_set_mismatch"),
        ("ordered",["XR4O2","KT735"],"reject","component_set_mismatch"),
        ("covered",["XR402"],"ambiguous","target_not_fully_readable"),
        ("partial",["XR402"],"ambiguous","target_not_fully_readable"),
        ("ordered",None,"ambiguous","bundle_context_unknown"),
    ]
    tasks = [task("R008",img,{} if models is None else {"declared_component_models":models})
             for img,models,_,_ in cases]
    def build(name, rules):
        records = []
        for rule in rules:
            file = official_root()/RULE_FILES[rule]
            records.append(next(r for r in map(json.loads,file.read_bytes().splitlines())
                                if (r["rule_id"],r["version"]) == (rule,"3.0")))
        src = trust/(name+".jsonl")
        write_lines(src,records)
        build_dir=folder/name
        receipt=trust/(name+".json")
        result=invoke("build","--rules",src,"--config",config,"--out",build_dir)
        receipt.write_text(json.dumps(result),"utf8")
        return build_dir,receipt,result

    def infer(name, artifact, receipt, batch):
        src=inputs/(name+".jsonl")
        dst=out/(name+".jsonl")
        write_lines(src,batch)
        run=invoke("infer","--input",src,"--artifacts",artifact,"--out",dst,receipt=receipt)
        assert run["errors"] == run["missing"] == 0
        trace=json.loads(Path(run["trace"]).read_bytes())
        versions={r["rule_id"]:r["artifact_version"] for r in trace["verified"]}
        rows=list(map(json.loads,dst.read_bytes().splitlines()))
        for t,r in zip(batch,rows,strict=True):
            validate_semantics("output",r,task=t,expected_artifact_version=versions[t["rule_id"]])
        return rows,trace

    artifact,receipt,build_result=build("r008",["R008"])
    loaded=invoke("load","--artifacts",artifact,"--config",config,"--root-sha256",build_result["root_sha256"],
                  "--rule-id","R008","--rule-version","3.0")
    assert loaded["executor_id"]=="rulepilot.r008.3.0"
    rows,trace=infer("cases",artifact,receipt,tasks)
    assert {"app.cli.r008","app.rules.advanced_f02"} <= trace["loaded_modules"].keys()
    for t,row,record,case in zip(tasks,rows,trace["records"],cases,strict=True):
        assert (row["label"],row["reason_code"])==case[2:], (case,row,record["observations"][0]["basis"])
        assert row["applicability"]==("unknown" if case[1] is None else "applicable")
        assert row["artifact_version"]==loaded["artifact_version"]
        e,=row["evidence"]
        assert e["material_id"]==t["materials"][0]["material_id"] and e["page_index"]==1 and e["bbox"]
        assert record["observations"][0]["ocr"]["lines"]
    for idx,terms in [(2,["缺少 ['p99']"]),(3,["多出 ['kt735']"]),(4,["缺少 ['xr4o2']","多出 ['xr402']"])]:
        assert all(term in rows[idx]["reason"] for term in terms)
    artifact,receipt,_=build("mixed",["B001","R007","R008"])
    b=task("B001","clear",{"market":"outside-Q"})
    b["materials"]=[]
    mixed,trace=infer("mixed",artifact,receipt,[b,task("R007","clear",{"declared_model":"XR402"}),tasks[2]])
    assert [r["reason_code"] for r in mixed]==["rule_not_applicable","models_match","component_set_mismatch"]
    assert len({r["artifact_version"] for r in mixed})==3
    assert mixed[-1]["artifact_version"]==loaded["artifact_version"]
    for r in trace["verified"]:
        assert r["executor_id"]==f"rulepilot.{r['rule_id'].lower()}.3.0"


def test_first_run(tmp_path):
    first_run(tmp_path/"release")


if __name__=="__main__":
    first_run(Path(sys.argv[1]).resolve())
