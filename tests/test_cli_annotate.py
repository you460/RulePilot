"""Full-line annotation contract, image-content controls and failure isolation."""
import json
from pathlib import Path
import shutil
import subprocess

import pytest

from test_b001_evidence import cli
from app.cli.annotate import targets_from, validate_row
from app.cli.runtime import BuildError
from app.protocol.errors import ProtocolError


def jsonl(path, rows):
    path.write_text("".join(json.dumps(row,ensure_ascii=False)+"\n" for row in rows),"utf8")


def fixture_inputs(directory):
    inputs = directory/"inputs"
    inputs.mkdir(parents=True,exist_ok=True)
    subprocess.run([shutil.which("pwsh"),"-NoProfile","-File",str(Path(__file__).with_name("annotation_images.ps1")),
                    "-Directory",str(inputs)],check=True)
    materials = [dict(material_id=name,page_index=page,relative_path=name+".png",
                      role="package_photos",media_type="image/png") for name,page in [("first",2),("second",5)]]
    task=dict(audit_unit_id="pair",sample_id="example",rule_id="B001",rule_version="3.0",
              review_date="2028-03-04",materials=materials,metadata=dict(declared_model="Lamp 82",
              package_longest_edge_mm=150,market="Q",category="桌面灯",power_mode="可充电",
              material_context={m["material_id"]:{"source_type":"photo"} for m in materials}))
    targets=[]
    for m in materials:
        for name,field in [("型号","model"),("材料编号","material_number")]:
            targets.append(dict(annotation_id=m["material_id"]+field,audit_unit_id="pair",material_id=m["material_id"],
                                page_index=m["page_index"],value_type="string_or_null",bbox_format="normalized_xyxy",
                                normalization="unicode_nfkc_strip",target="提取"+name+"完整文本行，包含字段名。"))
    jsonl(inputs/"tasks.jsonl",[task])
    jsonl(inputs/"targets.jsonl",targets)
    return task, targets


def iou(a,b):
    overlap=max(0,min(a[2],b[2])-max(a[0],b[0]))*max(0,min(a[3],b[3])-max(a[1],b[1]))
    return overlap/((a[2]-a[0])*(a[3]-a[1])+(b[2]-b[0])*(b[3]-b[1])-overlap)


def check_images(directory):
    inputs=directory/"inputs"
    tasks=[json.loads(s) for s in (inputs/"tasks.jsonl").read_bytes().splitlines()]
    targets=targets_from((inputs/"targets.jsonl").read_bytes())
    output=directory/"out/annotations.jsonl"
    rows=[json.loads(s) for s in output.read_bytes().splitlines()]
    trace=json.loads(next(output.parent.glob(output.name+".*.trace.json")).read_bytes())
    assert not trace["target_failures"]
    audit=trace["records"][0]["prediction"]
    assert audit["artifact_version"]==trace["artifact_versions"][tasks[0]["rule_version"]]
    expected=[("value","型号：Lamp 82"),("invalid_value","材料编号：QLAB-28416"),
              ("unreadable",None),("value","材料编号：QLAB-617825")]
    known=json.loads((inputs/"known-boxes.json").read_bytes())
    measurements=[]
    for row,target,(status,value) in zip(rows,targets,expected,strict=True):
        validate_row(row,tasks[0],target)
        assert (row["status"],row["value"])==(status,value)
        assert row["label"]==audit["label"]
        field="model" if "型号" in target["target"] else "material_number"
        px=known[row["material_id"]][field]
        box=[n/(720 if i%2 else 1120) for i,n in enumerate(px)]
        overlap=iou(row["bbox"],box)
        assert overlap>=.5
        if status == "unreadable":
            # A complete line includes its visible key to the left of the opaque value.
            x0, y0, x1, y1 = row["bbox"]
            assert x0 < box[0] and x1 >= box[2] and y0 <= box[1] and y1 >= box[3]
        measurements.append(dict(annotation_id=row["annotation_id"],known_px=px,predicted=row["bbox"],iou=overlap))
    wrong=dict(rows[0],bbox=rows[1]["bbox"])
    validate_row(wrong,tasks[0],targets[0])
    score=iou(wrong["bbox"],[v/(720 if i%2 else 1120) for i,v in enumerate(measurements[0]["known_px"])])
    assert score==0 and wrong["value"]==rows[0]["value"]
    (directory/"iou.json").write_text(json.dumps(dict(cases=measurements,wrong_line_iou=score),indent=2),"utf8")


def test_image_annotations(tmp_path):
    from test_b001_evidence import official_root
    fixture_inputs(tmp_path)
    out,trust=tmp_path/"out",tmp_path/"trust"
    out.mkdir()
    trust.mkdir()
    config=trust/"config.json"
    config.write_bytes(b"{}")
    receipt=trust/"build.json"
    build=tmp_path/"build"
    receipt.write_text(json.dumps(cli("build","--rules",official_root()/"01_规则包/基础规则版本.jsonl",
                                     "--config",config,"--out",build)),"utf8")
    inputs=tmp_path/"inputs"
    cli("annotate","--input",inputs/"tasks.jsonl","--targets",inputs/"targets.jsonl",
        "--artifacts",build,"--out",out/"annotations.jsonl",receipt=receipt)
    check_images(tmp_path)


@pytest.mark.parametrize("edit",[{"page_index":3},{"value":123},{"value":None},{"status":"unreadable"},
                                   {"bbox":[0,0,0,1]},{"bbox":[0,False,1,1]},{"bbox":[0,0,2,1]},{"bbox":[0,0,1,1]}])
def test_write_boundary(edit):
    from app.cli.runtime import threshold_sample
    task,_=threshold_sample("3.0",90)
    m=task["materials"][0]
    target=dict(audit_unit_id=task["audit_unit_id"],annotation_id="id",material_id=m["material_id"],
                page_index=m["page_index"],target="型号完整文本行",value_type="string_or_null",
                normalization="unicode_nfkc_strip",bbox_format="normalized_xyxy")
    row={k:target[k] for k in ("annotation_id","audit_unit_id","material_id","page_index")}
    row.update(status="value",value="型号：X",label="pass",bbox=[.1,.2,.3,.4])
    validate_row(row,task,target)
    with pytest.raises((ProtocolError,BuildError)):
        validate_row(dict(row,**edit),task,target)


def test_executor_exception_is_not_an_unreadable_annotation(tmp_path,monkeypatch):
    from app.cli import infer
    from app.cli.runtime import threshold_sample, sha
    task,_=threshold_sample("3.0",90)
    task["materials"]=[]
    source=tmp_path/"tasks.jsonl"
    jsonl(source,[task])
    target=dict(audit_unit_id=task["audit_unit_id"],annotation_id="broken-worker",material_id="material",
                page_index=1,target="型号完整文本行",value_type="string_or_null",
                normalization="unicode_nfkc_strip",bbox_format="normalized_xyxy")
    targets=tmp_path/"targets.jsonl"
    jsonl(targets,[target])
    def broken(*args):
        raise RuntimeError("fixture")
    monkeypatch.setattr(infer,"evaluate",broken)
    job=dict(input=str(source),input_sha256=sha(source.read_bytes()),targets=str(targets),
             targets_sha256=sha(targets.read_bytes()),output_root=str(tmp_path))
    record,=infer.execute_tasks(job,{"3.0":"fixture-version"})
    assert record["failure"]=="annotation_executor_failed"
    assert record["failure_type"]=="RuntimeError" and "prediction" not in record
