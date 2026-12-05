"""Run actual PNGs through the public infer command, including a version-only replay."""
from hashlib import sha256
import json
from pathlib import Path
import shutil
import subprocess
import sys

from test_b001_evidence import cli, official_root, validate_semantics


def write_tasks(path, rows):
    path.write_text("".join(json.dumps(row)+"\n" for row in rows), "utf8")


def run_batch(source, output, build, receipt):
    result = cli("infer","--input",source,"--artifacts",build,"--out",output,receipt=receipt)
    tasks = [json.loads(s) for s in source.read_bytes().splitlines()]
    rows = [json.loads(s) for s in output.read_bytes().splitlines()]
    versions = dict(json.loads(receipt.read_bytes())["artifact_versions"])
    trace = json.loads(Path(result["trace"]).read_bytes())
    assert trace["root_sha256"] == json.loads(receipt.read_bytes())["root_sha256"]
    for task,row,rec in zip(tasks,rows,trace["records"],strict=True):
        validate_semantics("output",row,task=task,expected_artifact_version=versions[task["rule_version"]])
        assert row["trace_id"]==rec["trace_id"] and row["execution_status"]=="completed"
        for obs in rec["observations"]:
            path = source.parent / obs["material"]["relative_path"]
            assert obs["sha256"]==sha256(path.read_bytes()).hexdigest()
    return rows, trace["records"]


def make_scene_task(name):
    materials = [dict(material_id=source, page_index=1, relative_path=source+".png",
                      media_type="image/png",role=role)
                 for source,role in [(name,"package_photos"),("proof","certificate_pages")]]
    return dict(audit_unit_id=name, sample_id="scene-"+name, rule_id="B001",
                rule_version="3.0", review_date="2028-01-01", materials=materials,
                metadata=dict(market="Q",category="桌面灯",power_mode="可充电",declared_model="XR482",
                              package_longest_edge_mm=150 if name in ("onbox","outside") else 90,
                              material_context={m["material_id"]:{"source_type":"photo"} for m in materials}))


def image_controls(directory):
    directory = directory.resolve()
    inputs,outputs,trust = (directory / s for s in ("scene/inputs","scene/outputs","trust"))
    for path in (inputs,outputs,trust):
        path.mkdir(parents=True,exist_ok=True)
    scripts = Path(__file__).resolve().parent
    for script in ("b001_evidence_images.ps1","b001_carrier_images.ps1"):
        subprocess.run([shutil.which("pwsh"),"-NoProfile","-File",str(scripts/script),"-Directory",str(inputs)],check=True)
    shutil.copyfile(inputs/"same.png",inputs/"proof.png")
    names = ["attached","onbox","outside","covered","detached"]
    tasks = list(map(make_scene_task,names))
    write_tasks(inputs/"tasks.jsonl",tasks)
    write_tasks(inputs/"version-only.jsonl",[dict(tasks[0],rule_version="3.1")])
    config = trust/"config.json"
    config.write_text("{}", "utf8")
    build = directory/"build"
    receipt = trust/"build.json"
    captured = cli("build","--rules",official_root()/"01_规则包/基础规则版本.jsonl","--config",config,"--out",build)
    receipt.write_text(json.dumps(captured),"utf8")
    rows, records = run_batch(inputs/"tasks.jsonl",outputs/"predictions.jsonl",build,receipt)
    other, replay = run_batch(inputs/"version-only.jsonl",outputs/"version-only.jsonl",build,receipt)
    expected = [("pass","requirements_satisfied"),("pass","requirements_satisfied"),
                ("ambiguous","label_carrier"),("ambiguous","tag_connection_unknown"),("reject","tag_detached")]
    assert [(r["label"],r["reason_code"]) for r in rows] == expected
    assert (other[0]["label"],other[0]["reason_code"]) == ("reject","tag_not_allowed_at_size")
    assert records[0]["facts"] == replay[0]["facts"]
    assert [o["sha256"] for o in records[0]["observations"]] == [o["sha256"] for o in replay[0]["observations"]]
    captions=[]
    for name,rec in zip(names,records,strict=True):
        obs=rec["observations"][0]
        ins=obs["record_inspection"]
        geo=ins["geometry"]
        label=rec["facts"]["labels"][0]
        assert label["voided"]=="no" and ins["basis"]=="twice_read_status_in_record" and ins["status_bbox"]
        assert geo["package_bbox"] and geo["label_bbox"]
        if name in ("onbox","outside"):
            captions.append([line["text"] for line in ins["local_ocr"]["lines"] if "粘" in line["text"]])
            assert label["printed_or_pasted"] is (True if name=="onbox" else None)
        else:
            assert label["attachment"]=={"attached":"attached","covered":"unknown","detached":"detached"}[name]
            assert label["connection_source"]==dict(material_id=name,page_index=1,bbox=geo["relation_bbox"])
        if name=="covered":
            assert geo["occlusion_px"] and label["connection_visible"] is None
        if name=="detached":
            assert geo["gap_px"] and label["connection_visible"] is False
    assert captions[0] and captions[0]==captions[1]


def test_carrier_images(tmp_path):
    image_controls(tmp_path)


if __name__=="__main__":
    image_controls(Path(sys.argv[1]))
