"""Local image-only B001 review using the deployed, verified infer command."""
import base64
import binascii
from datetime import date
import json
import os
from pathlib import Path
import subprocess
import sys
import tempfile
from threading import BoundedSemaphore
from typing import Literal
from uuid import uuid4

from app.cli import official
from .builds import local_workbench

from fastapi import APIRouter, HTTPException, Request
from pydantic import BaseModel, ConfigDict, Field, ValidationError
from starlette.concurrency import run_in_threadpool

router = APIRouter(prefix="/image-review")
ROOT = Path(__file__).resolve().parents[3]
LIMIT = 16 * 1024 * 1024
slots = BoundedSemaphore(2)
DEMO = ROOT / "pilots/b001-model"


class Page(BaseModel):
    model_config = ConfigDict(extra="forbid")
    role: Literal["package_photos", "certificate_pages"]
    source: Literal["photo", "design", "render", "unknown"]
    image: str
    page_index: int = Field(ge=1, le=10000)


class FieldTarget(BaseModel):
    model_config = ConfigDict(extra="forbid")
    page_number: int = Field(ge=1, le=8)
    field: Literal["型号", "材料编号"]


class Review(BaseModel):
    annotation: FieldTarget | None = None
    model_config = ConfigDict(extra="forbid")
    version: Literal["3.0", "3.1"]
    review_date: date
    market: str = Field(max_length=128)
    category: str = Field(max_length=128)
    power_mode: str = Field(max_length=128)
    declared_model: str = Field(max_length=128)
    package_longest_edge_mm: float | None = Field(default=None, gt=0, le=100000, allow_inf_nan=False)
    pages: list[Page] = Field(min_length=1,max_length=8)


class PositionPage(Page):
    role: Literal["package_photos"]
    standard_front: bool


class PositionReview(BaseModel):
    model_config = ConfigDict(extra="forbid")
    rule_id: Literal["R024","R027"]
    version: Literal["3.0"]
    review_date: date
    pages: list[PositionPage] = Field(min_length=1,max_length=8)


class HeightReview(BaseModel):
    model_config = ConfigDict(extra="forbid")
    rule_id: Literal["R039"]
    version: Literal["3.0"]
    review_date: date
    declared_height_cm: float = Field(gt=0, allow_inf_nan=False)
    mode: Literal["local", "replay", "loopback", "live"] = "local"
    pages: list[Page] = Field(min_length=1, max_length=1)


def height_config():
    cache = os.getenv("RULEPILOT_R039_CACHE")
    port = os.getenv("RULEPILOT_R039_LOCAL_PORT", "")
    return {
        "replay": cache if cache and Path(cache).is_absolute() and Path(cache).is_dir() else None,
        "loopback": port if port.isascii() and port.isdigit() and len(port)<=5 and 1<=int(port)<=65535 else None,
        "live": os.getenv("RULEPILOT_R039_ALLOW_LIVE")=="1" and bool(os.getenv("DASHSCOPE_API_KEY")),
    }


@router.get("/modes")
def modes(request: Request):
    local_workbench(request)
    return {key: bool(value) for key,value in height_config().items()}


@router.get("/example")
def example():
    folder = DEMO / "inputs"
    with (folder/"tasks.jsonl").open(encoding="utf8") as file:
        task = json.loads(file.readline())
    meta = task["metadata"]
    pages = []
    for m in task["materials"]:
        data = (folder/m["relative_path"]).read_bytes()
        pages.append(dict(role=m["role"], source=meta["material_context"][m["material_id"]]["source_type"],
                          page_index=m["page_index"], image=base64.b64encode(data).decode("ascii")))
    return dict(version=task["rule_version"], review_date=task["review_date"], pages=pages,
                **{k:meta[k] for k in ("market","category","power_mode","declared_model","package_longest_edge_mm")})


def prepare(review, folder):
    unit = uuid4().hex
    metadata = review.model_dump(exclude={"pages","version","review_date","rule_id","mode","annotation"},exclude_none=True)
    metadata = {k:v for k,v in metadata.items() if v != ""}
    metadata["material_context"] = {}
    materials = []
    for number,page in enumerate(review.pages,1):
        try:
            data = base64.b64decode(page.image,validate=True)
        except (ValueError,binascii.Error) as error:
            raise HTTPException(422,"图片编码无效。") from error
        if data.startswith(b"\x89PNG\r\n\x1a\n"):
            ext,mime = "png","image/png"
        elif data.startswith(b"\xff\xd8\xff"):
            ext,mime = "jpg","image/jpeg"
        else:
            raise HTTPException(422,"仅支持 PNG 和 JPEG 图片。")
        material_id = f"page-{number}"
        name = material_id+"."+ext
        (folder/name).write_bytes(data)
        materials.append(dict(material_id=material_id,page_index=page.page_index,role=page.role,
                              relative_path=name,media_type=mime))
        metadata["material_context"][material_id] = dict(source_type=page.source)
        if isinstance(page, PositionPage):
            context = metadata["material_context"][material_id]
            context["is_standard_front_view"] = page.standard_front
            if page.standard_front:
                context["face_id"] = "front"
    return dict(audit_unit_id=unit,sample_id=unit,rule_id=getattr(review,"rule_id","B001"),rule_version=review.version,
                review_date=review.review_date.isoformat(),metadata=metadata,materials=materials)


def annotate_field(task, selection, source, outputs, env):
    material = task["materials"][selection.page_number - 1]
    target = dict(annotation_id=uuid4().hex, audit_unit_id=task["audit_unit_id"],
                  material_id=material["material_id"], page_index=material["page_index"],
                  target=selection.field + "完整文本行", value_type="string_or_null",
                  normalization="unicode_nfkc_strip", bbox_format="normalized_xyxy")
    targets = source.with_name("targets.jsonl")
    targets.write_text(json.dumps(target, ensure_ascii=False) + "\n", "utf8")
    answer = outputs / "annotation.jsonl"
    proc = subprocess.run([sys.executable, "-B", "-X", "utf8", str(ROOT/"run.py"), "annotate",
                           "--input", str(source), "--targets", str(targets), "--artifacts",
                           str(ROOT/"artifacts"), "--out", str(answer)],
                          cwd=ROOT, env=env, capture_output=True, timeout=180)
    if proc.returncode == 0 and answer.is_file() and answer.stat().st_size:
        return dict(target=target, row=json.loads(answer.read_bytes()))
    trace = next(outputs.glob("annotation.jsonl.*.trace.json"), None)
    failures = json.loads(trace.read_bytes()).get("target_failures", []) if trace else []
    return dict(target=target, error=failures[0]["error"] if failures else "annotation_failed")


def run(review):
    selection = getattr(review, "annotation", None)
    if selection and selection.page_number > len(review.pages):
        raise HTTPException(422, "所选标注材料不存在，请重新选择材料页。")
    with tempfile.TemporaryDirectory(prefix="rulepilot-image-review-") as temp:
        base = Path(temp)
        inputs,outputs = base/"inputs",base/"outputs"
        inputs.mkdir()
        outputs.mkdir()
        task = prepare(review,inputs)
        source,answer = inputs/"tasks.jsonl",outputs/"rows.jsonl"
        source.write_text(json.dumps(task,ensure_ascii=False)+"\n","utf8")
        env = dict(os.environ)
        for key in ("RULEPILOT_BUILD_RECEIPT","RULEPILOT_QWEN_LIVE","RULEPILOT_QWEN_CACHE","DASHSCOPE_API_KEY"):
            env.pop(key,None)
        switches = []
        mode = getattr(review, "mode", "local")
        if mode != "local":
            config = height_config()
            if not config[mode]:
                raise HTTPException(409,"所选路径当前不可用，请切换到本机审核。")
            if mode == "live":
                env["DASHSCOPE_API_KEY"] = os.environ["DASHSCOPE_API_KEY"]
                switches = ["--qwen-live"]
            elif mode == "loopback":
                switches = ["--qwen-local-port", config[mode]]
            else:
                switches = ["--qwen-cache", config[mode]]
        proc = subprocess.run([sys.executable,"-B","-X","utf8",str(ROOT/"run.py"),"infer",
                               "--input",str(source),"--artifacts",str(ROOT/"artifacts"),"--out",str(answer),*switches],
                              cwd=ROOT,env=env,capture_output=True,timeout=180)
        if not answer.is_file():
            raise HTTPException(422,"审核未能完成，请核对图片、申报信息和本机构建。")
        result = json.loads(answer.read_bytes())
        if proc.returncode or result.get("execution_status")!="completed":
            raise HTTPException(422,"审核执行失败："+str(result.get("error_code") or "未完成"))
        trace = json.loads(next(outputs.glob("*.trace.json")).read_bytes())
        record = trace["records"][0]
        package_answers = sum(bool(e.get("request_id")) for e in record.get("package_replay", []))
        reviewed_pages = []
        if record.get("b001_visual_review"):
            for observation in record["observations"]:
                vision = observation.get("vision", {})
                if vision.get("mode") != "replay":
                    continue
                material = observation["material"]
                reviewed_pages.append(dict(material_id=material["material_id"], page_index=material["page_index"],
                                           model=vision["model"], image_sha256=observation["sha256"]))
        source_rows = official.sources()[official.RULE_FILES[result["rule_id"]]].splitlines()
        rule, = (r for r in map(json.loads, source_rows)
                 if (r["rule_id"], r["version"]) == (result["rule_id"], result["rule_version"]))
        extra = {}
        if isinstance(review, HeightReview):
            obs, = record["observations"]
            extra["route"] = dict(requested=mode, source=(obs.get("vision") or {}).get("mode","local"),
                                  calls=len(trace["model_calls"]), fallback=obs.get("local_fallback") if mode != "local" else None,
                                  image_sha256=obs["sha256"])
        if selection:
            extra["annotation"] = annotate_field(task, selection, source, outputs, env)
        return dict(**extra,task=task, prediction=result, rule_text=rule["rule_text"], root_sha256=trace["root_sha256"],
                    model_answers=int(extra["route"]["source"] != "local") if "route" in extra else package_answers + len(reviewed_pages),
                    reviewed_pages=reviewed_pages)


@router.post("")
async def image_review(request: Request):
    if request.headers.get("content-type","").split(";")[0].strip()!="application/json":
        raise HTTPException(415,"请使用 JSON 上传。")
    if not slots.acquire(blocking=False):
        raise HTTPException(429,"已有两个审核正在执行，请稍后重试。")
    try:
        body=bytearray()
        async for chunk in request.stream():
            if len(body)+len(chunk)>LIMIT:
                raise HTTPException(413,"上传过大，请缩小图片后重试。")
            body.extend(chunk)
        try:
            data=json.loads(body)
            if isinstance(data,dict) and data.get("rule_id")=="R039":
                local_workbench(request)
                payload=HeightReview.model_validate(data)
                if payload.pages[0].role != "package_photos":
                    raise HTTPException(422,"R039 需要一张包装材料图片。")
            elif isinstance(data,dict) and data.get("rule_id") in ("R024","R027"):
                local_workbench(request)
                payload=PositionReview.model_validate(data)
            else:
                payload=Review.model_validate(data)
        except (ValidationError, ValueError, UnicodeError) as error:
            raise HTTPException(422,"请核对申报字段、页码和图片数量。") from error
        try:
            return await run_in_threadpool(run,payload)
        except subprocess.TimeoutExpired as error:
            raise HTTPException(504,"本次审核超时，请减少材料后重试。") from error
    finally:
        slots.release()

