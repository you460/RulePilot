"""Local online image review for all built rules using the deployed, verified infer command."""
import base64
import binascii
from collections import OrderedDict
from copy import deepcopy
from datetime import date
import hashlib
import json
import os
from pathlib import Path
import subprocess
import sys
import tempfile
from threading import BoundedSemaphore
from typing import Any, Literal
from uuid import uuid4

from app.cli import official
from app.cli.runtime import ARTIFACT_KEYS
from .builds import local_workbench
from .rule_schemas import catalog
from .workbench_data import save_review

from fastapi import APIRouter, HTTPException, Request
from pydantic import BaseModel, ConfigDict, Field, ValidationError
from starlette.concurrency import run_in_threadpool

router = APIRouter(prefix="/image-review")
ROOT = Path(__file__).resolve().parents[3]
LIMIT = 16 * 1024 * 1024
slots = BoundedSemaphore(2)
DEMO = ROOT / "pilots/b001-model"
_REVIEW_CACHE: OrderedDict[str, dict] = OrderedDict()
_REVIEW_CACHE_MAX = 64


def _review_cache_key(task: dict, mode: str, selection) -> str:
    manifest_file = ROOT / "artifacts/artifact_manifest.json"
    manifest_tag = hashlib.sha256(manifest_file.read_bytes()).hexdigest()[:16] if manifest_file.is_file() else "none"
    payload = {
        "m": manifest_tag,
        "r": task["rule_id"],
        "v": task["rule_version"],
        "d": task["review_date"],
        "meta": task.get("metadata") or {},
        "mats": [(x["role"], x["page_index"], x["media_type"], x.get("_sha256", "")) for x in task.get("_mat_digests", [])],
        "mode": mode,
        "ann": selection.model_dump() if selection else None,
    }
    return hashlib.sha256(json.dumps(payload, sort_keys=True, ensure_ascii=False).encode("utf-8")).hexdigest()


class Page(BaseModel):
    model_config = ConfigDict(extra="forbid")
    role: Literal["package_photos", "certificate_pages"]
    source: Literal["photo", "design", "render", "unknown"]
    image: str
    page_index: int = Field(ge=1, le=10000)


class FieldTarget(BaseModel):
    model_config = ConfigDict(extra="forbid")
    page_number: int = Field(ge=1, le=16)
    field: str = Field(min_length=1, max_length=64)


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
    pages: list[Page] = Field(min_length=1, max_length=8)


class PositionPage(Page):
    role: Literal["package_photos"]
    standard_front: bool


class PositionReview(BaseModel):
    model_config = ConfigDict(extra="forbid")
    rule_id: Literal["R024", "R027"]
    version: Literal["3.0"]
    review_date: date
    pages: list[PositionPage] = Field(min_length=1, max_length=8)


class HeightReview(BaseModel):
    model_config = ConfigDict(extra="forbid")
    rule_id: Literal["R039"]
    version: Literal["3.0"]
    review_date: date
    declared_height_cm: float = Field(gt=0, allow_inf_nan=False)
    mode: Literal["local", "replay", "loopback", "live"] = "local"
    pages: list[Page] = Field(min_length=1, max_length=1)


class GenericPage(BaseModel):
    model_config = ConfigDict(extra="forbid")
    material_id: str | None = Field(default=None, max_length=128)
    role: str = Field(min_length=1, max_length=128)
    source: Literal["photo", "design", "render", "unknown"] = "unknown"
    image: str
    page_index: int = Field(ge=1, le=10000)
    standard_front: bool | None = None
    face_id: str | None = Field(default=None, max_length=64)
    document_id: str | None = Field(default=None, max_length=128)
    component_id: str | None = Field(default=None, max_length=128)
    context: dict[str, Any] | None = None


class GenericReview(BaseModel):
    model_config = ConfigDict(extra="forbid")
    rule_id: str = Field(min_length=1, max_length=64)
    version: str = Field(min_length=1, max_length=32)
    review_date: date
    metadata: dict[str, Any] = Field(default_factory=dict)
    pages: list[GenericPage] = Field(min_length=1, max_length=16)
    mode: Literal["local", "replay", "loopback", "live"] = "local"
    annotation: FieldTarget | None = None


def height_config():
    cache = os.getenv("RULEPILOT_R039_CACHE")
    port = os.getenv("RULEPILOT_R039_LOCAL_PORT", "")
    has_key = bool(os.getenv("OPENAI_API_KEY") or os.getenv("DASHSCOPE_API_KEY"))
    return {
        "replay": cache if cache and Path(cache).is_absolute() and Path(cache).is_dir() else None,
        "loopback": port if port.isascii() and port.isdigit() and len(port) <= 5 and 1 <= int(port) <= 65535 else None,
        "live": has_key and os.getenv("RULEPILOT_QWEN_LIVE", "1") != "0",
    }


@router.get("/modes")
def modes(request: Request):
    local_workbench(request)
    return {key: bool(value) for key, value in height_config().items()}


@router.get("/rules")
def rules_catalog(request: Request):
    local_workbench(request)
    return catalog()


@router.get("/example")
def example(sample: Literal["original", "public"] = "original", rule_id: str = "B001"):
    if sample == "public":
        official_root = Path(json.loads((ROOT / "docs/a1-official-files.json").read_bytes())["official_root"])
        folder = official_root / "03_公开开发集/inputs"
        rows = [json.loads(line) for line in (folder / "audit_inputs.jsonl").read_bytes().splitlines() if line.strip()]
        if rule_id == "B001":
            task = next((row for row in rows if row["audit_unit_id"] == "uacad3509c7458635ad08e059c417da11"), None)
        else:
            task = next((row for row in rows if row["rule_id"] == rule_id), None)
        if task is None:
            raise HTTPException(404, f"当前公开开发集中没有规则 {rule_id} 的演示任务。")
    else:
        folder = DEMO / "inputs"
        with (folder / "tasks.jsonl").open(encoding="utf8") as file:
            task = json.loads(file.readline())
    meta = deepcopy(task.get("metadata") or {})
    material_ctx = meta.pop("material_context", {}) or {}
    pages = []
    for m in task["materials"]:
        file = (folder / m["relative_path"]).resolve()
        if not file.is_relative_to(folder.resolve()):
            raise HTTPException(422, "样例材料路径无效。")
        data = file.read_bytes()
        ctx = dict(material_ctx.get(m["material_id"]) or {})
        pages.append(dict(
            material_id=m["material_id"],
            role=m["role"],
            source=ctx.get("source_type", "unknown"),
            page_index=m["page_index"],
            standard_front=ctx.get("is_standard_front_view") is True,
            face_id=ctx.get("face_id"),
            document_id=ctx.get("document_id"),
            component_id=ctx.get("component_id"),
            context=ctx,
            image=base64.b64encode(data).decode("ascii"),
        ))
    result = dict(
        rule_id=task["rule_id"],
        version=task["rule_version"],
        review_date=task["review_date"],
        metadata=meta,
        pages=pages,
    )
    if task["rule_id"] == "B001":
        for k in ("market", "category", "power_mode", "declared_model", "package_longest_edge_mm"):
            if k in meta:
                result[k] = meta[k]
    return result


def _clean_metadata(raw: dict[str, Any]) -> dict[str, Any]:
    cleaned: dict[str, Any] = {}
    for k, v in raw.items():
        if k == "material_context":
            continue
        if v is None or v == "":
            continue
        if isinstance(v, dict):
            nested = {nk: nv for nk, nv in v.items() if nv is not None and nv != ""}
            if nested:
                cleaned[k] = nested
        else:
            cleaned[k] = v
    return cleaned


def _ensure_rule_executable(rule_id: str, version: str):
    if (rule_id, version) not in ARTIFACT_KEYS:
        raise HTTPException(422, f"规则 {rule_id}（版本 {version}）未在当前正式执行器中注册。")
    engine_dir = ROOT / "artifacts/engine" / rule_id / version
    if not (engine_dir / "rules/record.json").is_file():
        raise HTTPException(422, f"规则 {rule_id}（版本 {version}）尚未完成本机构建，请先在规则库构建。")


def prepare(review, folder):
    rule_id = getattr(review, "rule_id", "B001")
    version = review.version
    _ensure_rule_executable(rule_id, version)
    unit = uuid4().hex

    if isinstance(review, GenericReview):
        metadata = _clean_metadata(deepcopy(review.metadata))
        base_ctx = deepcopy(review.metadata.get("material_context")) if isinstance(review.metadata.get("material_context"), dict) else {}
    else:
        metadata = review.model_dump(exclude={"pages", "version", "review_date", "rule_id", "mode", "annotation"}, exclude_none=True)
        metadata = {k: v for k, v in metadata.items() if v != ""}
        base_ctx = {}

    metadata["material_context"] = {}
    materials = []
    used_ids: set[str] = set()
    for number, page in enumerate(review.pages, 1):
        try:
            data = base64.b64decode(page.image, validate=True)
        except (ValueError, binascii.Error) as error:
            raise HTTPException(422, "图片编码无效。") from error
        if data.startswith(b"\x89PNG\r\n\x1a\n"):
            ext, mime = "png", "image/png"
        elif data.startswith(b"\xff\xd8\xff"):
            ext, mime = "jpg", "image/jpeg"
        else:
            raise HTTPException(422, "仅支持 PNG 和 JPEG 图片。")

        raw_mid = (getattr(page, "material_id", None) or "").strip()
        material_id = raw_mid or f"page-{number}"
        if material_id in used_ids:
            raise HTTPException(422, f"材料编号重复：{material_id}，请确保每页材料编号唯一。")
        used_ids.add(material_id)

        disk_name = f"page-{number}.{ext}"
        (folder / disk_name).write_bytes(data)
        materials.append(dict(
            material_id=material_id,
            page_index=page.page_index,
            role=page.role.strip(),
            relative_path=disk_name,
            media_type=mime,
        ))

        ctx = dict(base_ctx.get(material_id) or {}) if isinstance(base_ctx.get(material_id), dict) else {}
        if isinstance(getattr(page, "context", None), dict):
            ctx.update(page.context)
        ctx["source_type"] = page.source

        if isinstance(page, PositionPage):
            ctx["is_standard_front_view"] = page.standard_front
            if page.standard_front:
                ctx["face_id"] = "front"
        elif isinstance(page, GenericPage):
            if page.standard_front is True:
                ctx["is_standard_front_view"] = True
                ctx.setdefault("face_id", "front")
            elif page.standard_front is False:
                ctx.pop("is_standard_front_view", None)
            if page.face_id:
                ctx["face_id"] = page.face_id.strip()
            if page.document_id:
                ctx["document_id"] = page.document_id.strip()
            if page.component_id:
                ctx["component_id"] = page.component_id.strip()

        metadata["material_context"][material_id] = ctx

    return dict(
        audit_unit_id=unit,
        sample_id=unit,
        rule_id=rule_id,
        rule_version=version,
        review_date=review.review_date.isoformat(),
        metadata=metadata,
        materials=materials,
    )


def annotate_field(task, selection, source, outputs, env):
    material = task["materials"][selection.page_number - 1]
    target = dict(
        annotation_id=uuid4().hex,
        audit_unit_id=task["audit_unit_id"],
        material_id=material["material_id"],
        page_index=material["page_index"],
        target=selection.field + "完整文本行",
        value_type="string_or_null",
        normalization="unicode_nfkc_strip",
        bbox_format="normalized_xyxy",
    )
    targets = source.with_name("targets.jsonl")
    targets.write_text(json.dumps(target, ensure_ascii=False) + "\n", "utf8")
    answer = outputs / "annotation.jsonl"
    proc = subprocess.run(
        [sys.executable, "-B", "-X", "utf8", str(ROOT / "run.py"), "annotate",
         "--input", str(source), "--targets", str(targets), "--artifacts",
         str(ROOT / "artifacts"), "--out", str(answer)],
        cwd=ROOT, env=env, capture_output=True, timeout=180,
    )
    if proc.returncode == 0 and answer.is_file() and answer.stat().st_size:
        return dict(target=target, row=json.loads(answer.read_bytes()))
    trace = next(outputs.glob("annotation.jsonl.*.trace.json"), None)
    failures = json.loads(trace.read_bytes()).get("target_failures", []) if trace else []
    return dict(target=target, error=failures[0]["error"] if failures else "annotation_failed")


def _load_rule_info(rule_id: str, version: str):
    if rule_id in official.RULE_FILES:
        source_rows = official.sources()[official.RULE_FILES[rule_id]].splitlines()
        for row in map(json.loads, source_rows):
            if (row["rule_id"], row["version"]) == (rule_id, version):
                return row
    rec_path = ROOT / "artifacts/engine" / rule_id / version / "rules/record.json"
    if rec_path.is_file():
        return json.loads(rec_path.read_bytes())
    return {"title": rule_id, "rule_text": ""}


def run(review):
    rule_id = getattr(review, "rule_id", "B001")
    selection = getattr(review, "annotation", None)
    if selection:
        if selection.page_number > len(review.pages):
            raise HTTPException(422, "所选标注材料不存在，请重新选择材料页。")
    with tempfile.TemporaryDirectory(prefix="rulepilot-image-review-") as temp:
        base = Path(temp)
        inputs, outputs = base / "inputs", base / "outputs"
        inputs.mkdir()
        outputs.mkdir()
        task = prepare(review, inputs)
        mat_digests = [
            {"role": m["role"], "page_index": m["page_index"], "media_type": m["media_type"],
             "_sha256": hashlib.sha256((inputs / m["relative_path"]).read_bytes()).hexdigest()}
            for m in task["materials"]
        ]
        mode = getattr(review, "mode", "local")
        ckey = _review_cache_key({**task, "_mat_digests": mat_digests}, mode, selection)
        cached = _REVIEW_CACHE.get(ckey)
        if cached is not None:
            _REVIEW_CACHE.move_to_end(ckey)
            cached_copy = deepcopy(cached)
            fresh_id = uuid4().hex
            cached_copy["task"]["audit_unit_id"] = fresh_id
            cached_copy["task"]["sample_id"] = fresh_id
            cached_copy["prediction"]["audit_unit_id"] = fresh_id
            if isinstance(cached_copy.get("trace_record"), dict):
                cached_copy["trace_record"]["audit_unit_id"] = fresh_id
            if isinstance(cached_copy.get("annotation"), dict):
                if isinstance(cached_copy["annotation"].get("target"), dict):
                    cached_copy["annotation"]["target"]["audit_unit_id"] = fresh_id
                if isinstance(cached_copy["annotation"].get("row"), dict):
                    cached_copy["annotation"]["row"]["audit_unit_id"] = fresh_id
            cached_copy["cache_hit"] = True
            return save_review(cached_copy, review)
        source, answer = inputs / "tasks.jsonl", outputs / "rows.jsonl"
        source.write_text(json.dumps(task, ensure_ascii=False) + "\n", "utf8")
        env = dict(os.environ)
        for key in ("RULEPILOT_BUILD_RECEIPT", "RULEPILOT_QWEN_LIVE", "RULEPILOT_QWEN_CACHE", "DASHSCOPE_API_KEY", "OPENAI_API_KEY"):
            env.pop(key, None)
        switches = []
        if mode != "local":
            config = height_config()
            if not config[mode]:
                raise HTTPException(409, "所选路径当前不可用，请切换到本机审核。")
            if mode == "live":
                for env_k in ("OPENAI_API_KEY", "OPENAI_BASE_URL", "DASHSCOPE_API_KEY"):
                    if os.environ.get(env_k):
                        env[env_k] = os.environ[env_k]
                switches = ["--qwen-live"]
            elif mode == "loopback":
                switches = ["--qwen-local-port", config[mode]]
            else:
                switches = ["--qwen-cache", config[mode]]
        proc = subprocess.run(
            [sys.executable, "-B", "-X", "utf8", str(ROOT / "run.py"), "infer",
             "--input", str(source), "--artifacts", str(ROOT / "artifacts"), "--out", str(answer), *switches],
            cwd=ROOT, env=env, capture_output=True, timeout=180,
        )
        if not answer.is_file():
            raise HTTPException(422, "审核未能完成，请核对图片、申报信息和本机构建。")
        result = json.loads(answer.read_bytes())
        if proc.returncode or result.get("execution_status") != "completed":
            raise HTTPException(422, "审核执行失败：" + str(result.get("error_code") or "未完成"))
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
                reviewed_pages.append(dict(
                    material_id=material["material_id"],
                    page_index=material["page_index"],
                    model=vision["model"],
                    image_sha256=observation["sha256"],
                ))
        rule = _load_rule_info(result["rule_id"], result["rule_version"])
        extra = {}
        if rule_id == "R039" and record.get("observations"):
            obs = record["observations"][0]
            extra["route"] = dict(
                requested=mode,
                source=(obs.get("vision") or {}).get("mode", "local"),
                calls=len(trace["model_calls"]),
                fallback=obs.get("local_fallback") if mode != "local" else None,
                image_sha256=obs["sha256"],
            )
        if selection:
            extra["annotation"] = annotate_field(task, selection, source, outputs, env)
        review_payload = dict(
            **extra,
            task=task,
            prediction=result,
            rule_title=rule["title"],
            trace_record=record,
            rule_text=rule["rule_text"],
            root_sha256=trace["root_sha256"],
            model_answers=int(extra["route"]["source"] != "local") if "route" in extra else package_answers + len(reviewed_pages),
            reviewed_pages=reviewed_pages,
            cache_hit=False,
        )
        _REVIEW_CACHE[ckey] = deepcopy(review_payload)
        while len(_REVIEW_CACHE) > _REVIEW_CACHE_MAX:
            _REVIEW_CACHE.popitem(last=False)
        return save_review(review_payload, review)


def _parse_payload(data: Any, request: Request):
    if not isinstance(data, dict):
        raise ValueError("invalid_payload")
    # Generic payload path (explicit metadata object or any non-legacy rule_id)
    rule_id = data.get("rule_id")
    if "metadata" in data or (rule_id and rule_id not in ("B001", "R024", "R027", "R039")):
        local_workbench(request)
        payload = GenericReview.model_validate(data)
        if payload.rule_id == "R039" and (len(payload.pages) != 1 or payload.pages[0].role != "package_photos"):
            raise HTTPException(422, "R039 需要一张包装材料图片。")
        return payload
    if rule_id == "R039":
        local_workbench(request)
        payload = HeightReview.model_validate(data)
        if payload.pages[0].role != "package_photos":
            raise HTTPException(422, "R039 需要一张包装材料图片。")
        return payload
    if rule_id in ("R024", "R027"):
        local_workbench(request)
        return PositionReview.model_validate(data)
    return Review.model_validate(data)


@router.post("")
async def image_review(request: Request):
    if request.headers.get("content-type", "").split(";")[0].strip() != "application/json":
        raise HTTPException(415, "请使用 JSON 上传。")
    if not slots.acquire(blocking=False):
        raise HTTPException(429, "已有两个审核正在执行，请稍后重试。")
    try:
        body = bytearray()
        async for chunk in request.stream():
            if len(body) + len(chunk) > LIMIT:
                raise HTTPException(413, "上传过大，请缩小图片后重试。")
            body.extend(chunk)
        try:
            data = json.loads(body)
            payload = _parse_payload(data, request)
        except HTTPException:
            raise
        except (ValidationError, ValueError, UnicodeError) as error:
            raise HTTPException(422, "请核对申报字段、页码和图片数量。") from error
        try:
            return await run_in_threadpool(run, payload)
        except subprocess.TimeoutExpired as error:
            raise HTTPException(504, "本次审核超时，请减少材料后重试。") from error
    finally:
        slots.release()
