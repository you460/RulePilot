"""Local workbench evaluation against a fixed, synthetic dataset."""
import hashlib
import json
from pathlib import Path
from uuid import UUID

from fastapi import APIRouter, Depends, HTTPException
from fastapi.responses import Response
from pydantic import BaseModel, ConfigDict, StrictBool

from app import evaluation, evaluation_batch
from app.api.builds import local_workbench
from app.cli.runtime import safe_path

router = APIRouter(prefix="/plugin-batches", dependencies=[Depends(local_workbench)])
PLUGINS = ("quality","evidence")
DATA = evaluation.EVALUATION / "datasets/synthetic-code"
RUNS = evaluation.EVALUATION.parent / "runtime/ui-plugin-config-01/runs"
PINS = {
    "inputs/tasks.jsonl":"e0b86bc5fc1ae4e5ac3f681740b62697fd9a707bc0f8dd8798c33049a740721f",
    "inputs/page.png":"19daa63c0d909c44d959a12de68b8830f912f9e05fa17b7e80f6ce2b6b8390f6",
    "outputs.jsonl":"f13910e93572fb268068a2dff9b94ead69c3a28ab2152ccb0837f99074903979",
    "synthetic-truth.jsonl":"36659b58aba11750d86540d51b06d1702f1b3b415d28a9bd28c586634cf70d87",
}


class Choices(BaseModel):
    model_config = ConfigDict(extra="forbid")
    quality: StrictBool
    evidence: StrictBool


@router.get("")
def catalog():
    rows=[]
    for name in PLUGINS:
        identity,_,cfg=evaluation._resolve(name)
        rows.append({**identity,"available":cfg["enabled"]})
    return {"dataset":"合成编号页 · 1 个任务 / 1 张 PNG","plugins":rows}


@router.post("",status_code=201)
def submit(body: Choices):
    for name,digest in PINS.items():
        try:
            actual=hashlib.sha256(safe_path(DATA/name).read_bytes()).hexdigest()
        except (OSError,ValueError) as exc:
            raise HTTPException(409,"登记的自造数据不可读："+name) from exc
        if actual!=digest:
            raise HTTPException(409,"登记的自造数据摘要不符："+name)
    for folder in (RUNS.parent.parent,RUNS.parent,RUNS):
        folder.mkdir(exist_ok=True)
        safe_path(folder)
    _,batch=evaluation_batch.run_batch(PLUGINS, DATA/"inputs/tasks.jsonl",DATA/"outputs.jsonl",
        DATA/"synthetic-truth.jsonl",RUNS,disabled=[k for k,v in body.model_dump().items() if not v])
    return {"batch_id":batch["batch_id"]}


@router.get("/{batch_id}")
def detail(batch_id: UUID):
    directory=RUNS/str(batch_id)
    file=directory/"batch.json"
    if not file.exists():
        raise HTTPException(404,"未找到该插件批次")
    try:
        index=json.loads(safe_path(file).read_bytes())
        if index["batch_id"]!=str(batch_id) or index["selected"]!=list(PLUGINS):
            raise ValueError("batch identity")
        items=[]
        for i,row in enumerate(index["results"],1):
            if row["plugin_id"]!=PLUGINS[i-1]:
                raise ValueError("plugin identity")
            report=None
            if row.get("report"):
                expected=f"{i:03d}.json"
                if row["report"]!=expected:
                    raise ValueError("report path")
                raw=safe_path(directory/expected).read_bytes()
                if hashlib.sha256(raw).hexdigest()!=row["report_sha256"]:
                    raise ValueError("report digest")
                report=json.loads(raw)
                if report["plugin_id"]!=row["plugin_id"]:
                    raise ValueError("report identity")
            items.append({**row,"data":report})
        return {"batch_id":index["batch_id"],"status":index["status"],"results":items}
    except (OSError,ValueError,KeyError,IndexError,TypeError) as exc:
        raise HTTPException(409,"批次索引或报告无法核对，请检查本机批次目录") from exc


@router.get("/{batch_id}/export")
def export_results(batch_id: UUID):
    batch = detail(batch_id)
    if batch["status"] not in {"complete", "finished_with_errors"} or len(batch["results"]) != len(PLUGINS):
        raise HTTPException(409, "批次尚无完整结果可导出")
    lines = []
    for row in batch["results"]:
        report = row["data"]
        record = {
            "batch_id": batch["batch_id"],
            "plugin_id": row["plugin_id"],
            "plugin_version": report["plugin_version"] if report else row.get("plugin_version"),
            "status": row["status"],
            "worker_exit": row.get("worker_exit"),
            "metrics": report["metrics"] if report else None,
            "error_codes": [error["code"] for error in row["errors"]],
            "report_sha256": row.get("report_sha256"),
        }
        lines.append(json.dumps(record, ensure_ascii=False, allow_nan=False, separators=(",", ":")))
    return Response(
        content="\n".join(lines) + "\n",
        media_type="application/x-ndjson",
        headers={"Content-Disposition": f'attachment; filename="plugin-results-{batch_id}.jsonl"'},
    )
