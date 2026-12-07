"""Loopback-only workbench adapter for a single pinned CLI build."""
import hashlib
import json
import subprocess
import sys
from threading import Lock
from time import sleep
from datetime import datetime, timezone
from pathlib import Path
from typing import Literal
from uuid import UUID, uuid5

from fastapi import APIRouter, Depends, HTTPException, Request
from pydantic import BaseModel, ConfigDict
from app.cli import official
from app.cli.runtime import ARTIFACT_KEYS, ROOT, safe_path


def local_workbench(request: Request):
    workspace_origin = getattr(request.app.state, "workspace_origin", None)
    origin = request.headers.get("origin")
    if workspace_origin:
        # Browsers omit Origin on same-origin GET requests.
        allowed = origin == workspace_origin or (
            origin is None and request.method == "GET"
            and request.headers.get("sec-fetch-site") == "same-origin"
        )
    else:
        allowed = origin in {"http://127.0.0.1:5173", "http://localhost:5173"}
    if (not request.client or request.client.host not in {"127.0.0.1", "::1"}
            or request.url.hostname not in {"127.0.0.1", "localhost", "::1"}
            or not allowed):
        raise HTTPException(403, "仅允许本机工作台访问构建记录")


router = APIRouter(prefix="/builds", dependencies=[Depends(local_workbench)])
JOBS = ROOT / "runtime/ui-build-one-01/jobs"
CONFIG = {}
_record_io = Lock()


class BuildInput(BaseModel):
    model_config = ConfigDict(extra="forbid")
    rule_id: str
    rule_version: str
    record: dict | None = None
    request_id: UUID
    retry_of: UUID | None = None


def save(path, obj):
    tmp = path.with_suffix(".tmp")
    tmp.write_text(json.dumps(obj, ensure_ascii=False, indent=2), encoding="utf-8")
    # Windows readers may briefly deny delete-sharing on the old file.
    for attempt in range(20):
        try:
            with _record_io:
                tmp.replace(path)
            return
        except PermissionError:
            if attempt == 19:
                raise
            sleep(0.025)


def timestamp():
    return datetime.now(timezone.utc).isoformat()


def response(job):
    # All clients retrying the same failed attempt address the same successor.
    if job["status"] == "failed" and job["pid"] is not None and job["exit_code"] is None:
        return {**job, "status": "started"}
    if job["status"] == "failed":
        return {**job, "retry_id": str(uuid5(UUID(job["job_id"]), "rulepilot/build/retry/v1"))}
    return job


@router.get("/{job_id}")
def status(job_id: UUID):
    file = JOBS / str(job_id) / "job.json"
    if not file.exists():
        raise HTTPException(404, "未找到该构建记录")
    with _record_io:
        raw = safe_path(file).read_bytes()
    return response(json.loads(raw))


@router.post("", status_code=200)
def start(body: BuildInput):
    if (body.rule_id, body.rule_version) not in ARTIFACT_KEYS:
        raise HTTPException(422, "此规则或版本尚无已核验的执行器。请选择资料包中的正式规则记录。")
    if body.record is not None:
        source = official.sources()[official.RULE_FILES[body.rule_id]]
        if not any(json.loads(line) == body.record for line in source.splitlines() if line.strip()) or (
                body.record.get("rule_id"), body.record.get("version")) != (body.rule_id, body.rule_version):
            raise HTTPException(422, "上传原文与指定版本的官方记录不一致。请核对规则 ID、版本和原文后重新提交。")
    return start_job(body)


def start_job(body):
    for parent in (ROOT / "runtime", JOBS.parent, JOBS):
        parent.mkdir(exist_ok=True)
        safe_path(parent)
    parent_id = str(body.retry_of) if body.retry_of else None
    if body.retry_of:
        parent = status(body.retry_of)
        if (parent.get("retry_id") != str(body.request_id) or parent["rule_id"] != body.rule_id
                or parent["rule_version"] != body.rule_version):
            raise HTTPException(409, "仅可使用已确认失败任务的重试键")
    directory = JOBS / str(body.request_id)
    if not parent_id and body.request_id.version == 5 and not directory.exists():
        raise HTTPException(409, "重试键须与原任务一起提交")
    try:
        directory.mkdir()
    except FileExistsError:
        if not (directory / "job.json").exists():
            raise HTTPException(409, "该键已被占用，尚无可查询记录；请保留该键再查询")
        existing = status(body.request_id)
        if (existing.get("retry_of") != parent_id or existing["rule_id"] != body.rule_id
                or existing["rule_version"] != body.rule_version):
            raise HTTPException(409, "请求键已关联其他任务")
        return existing
    out = directory / "build"
    config = directory / "config.json"
    rules = directory / "rules.jsonl"
    interpreter = sys.executable
    argv = list(map(str, (interpreter, "-B", "-m", "build_timing", "build", "--rules", rules,
                          "--config", config, "--out", out)))
    job = {"job_id": str(body.request_id), "rule_id": body.rule_id, "rule_version": body.rule_version,
           "status": "started", "started": timestamp(), "argv": argv, "cwd": str(ROOT / "backend"),
           "pid": None, "exit_code": None}
    if parent_id:
        job["retry_of"] = parent_id
    log = directory / "job.json"
    save(log, job)
    try:
        source = official.RULE_FILES[body.rule_id]
        data = official.sources()
        selected = [r for line in data[source].splitlines() if line.strip()
                    and (r := json.loads(line)).get("rule_id") == body.rule_id and r.get("version") == body.rule_version]
        if len(selected) != 1:
            raise ValueError("允许的官方规则记录缺失或重复")
        rules.write_text(json.dumps(getattr(body, "record", None) or selected[0], ensure_ascii=False) + "\n", encoding="utf-8")
        save(config, CONFIG)
        with (directory / "stdout.json").open("xb") as stdout, (directory / "stderr.log").open("xb") as stderr:
            with subprocess.Popen(argv, cwd=job["cwd"], stdin=subprocess.DEVNULL, stdout=stdout, stderr=stderr,
                                  creationflags=subprocess.CREATE_NO_WINDOW) as proc:
                job["pid"] = proc.pid
                try:
                    save(log, job)
                finally:
                    job["exit_code"] = proc.wait()
        if job["exit_code"]:
            detail = (directory / "stderr.log").read_bytes()
            try:
                code = json.loads(detail.decode("utf-8", errors="replace")).get("error")
            except ValueError:
                code = None
            if not code and b"Fatal Python error:" in detail and b"No module named 'encodings'" in detail:
                code = "python_stdlib_unavailable：构建解释器无法加载标准库，请核对 PYTHONHOME 和 Python 安装后重试"
            raise ValueError(code or "CLI 构建失败，请检查 stderr.log")
        receipt = json.loads((directory / "stdout.json").read_bytes())
        manifest = (out / "artifact_manifest.json").read_bytes()
        entry, = json.loads(manifest)["entries"]
        tool = official.hash_tool(data[official.HASH_PATH])
        if (receipt["status"] != "complete" or receipt["reused"] is not False or Path(receipt["path"]) != out
                or entry["rule_id"] != body.rule_id or entry["rule_version"] != body.rule_version
                or entry["path"] != f"engine/{body.rule_id}/{body.rule_version}"
                or receipt["artifact_versions"] != [[ARTIFACT_KEYS[body.rule_id, body.rule_version], entry["artifact_version"]]]
                or receipt["root_sha256"] != tool.tree_digest(out)
                or entry["sha256"] != tool.path_digest(out / entry["path"])):
            raise ValueError("新建产物与清单或收据不匹配")
        job.update(status="complete", rule_text=selected[0]["rule_text"], entry=entry, root_sha256=receipt["root_sha256"],
                   manifest_sha256=hashlib.sha256(manifest).hexdigest())
    except (OSError, ValueError, KeyError, TypeError) as exc:
        job.update(status="failed", error=str(exc))
    job["finished"] = timestamp()
    save(log, job)
    return response(job)
