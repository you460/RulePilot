"""Run the installed offline CLI on the public development set, then score its outputs."""
from datetime import datetime, timezone
import hashlib
import json
import os
from pathlib import Path
import subprocess
import sys
from threading import Lock, Thread
from uuid import uuid4

from fastapi import APIRouter, Depends, HTTPException
from app.api.builds import local_workbench
from app.cli.runtime import ROOT

router = APIRouter(prefix="/public-evaluation", dependencies=[Depends(local_workbench)])
storage = ROOT / "runtime/public-evaluation"
lock = Lock()
current = None


def read(path):
    return json.loads(path.read_bytes())


def save(path, data):
    temporary = path.with_suffix(".tmp")
    temporary.write_text(json.dumps(data, ensure_ascii=False), encoding="utf8")
    temporary.replace(path)


def execute(job):
    global current
    try:
        public = Path(read(ROOT/"docs/a1-official-files.json")["official_root"]) / "03_公开开发集"
        inputs = public/"inputs/audit_inputs.jsonl"
        gold = public/"references/audit_gold.jsonl"
        receipt = ROOT/"trust/build.json"
        outputs = job/"predictions.jsonl"
        env = {k:v for k,v in os.environ.items() if not k.startswith("RULEPILOT_") and k != "DASHSCOPE_API_KEY"}
        env["RULEPILOT_BUILD_RECEIPT"] = str(receipt)

        def call(*args):
            subprocess.run([sys.executable, "-B", "-X", "utf8", ROOT/"run.py", *args],
                           cwd=ROOT, env=env, capture_output=True, check=True, timeout=3600)

        call("infer", "--input", inputs, "--artifacts", ROOT/"artifacts", "--out", outputs)
        for plugin in ("quality", "evidence"):
            options = ["--artifact-receipt", receipt, hashlib.sha256(receipt.read_bytes()).hexdigest()] if plugin == "quality" else []
            call("evaluate", "--plugin", plugin, "--inputs", inputs, "--outputs", outputs,
                 "--references", gold, "--out", job/(plugin+".json"), *options)
        quality = read(job/"quality.json")
        evidence = read(job/"evidence.json")
        if quality["errors"] or evidence["errors"]:
            raise ValueError("评分插件返回错误，请检查该批次的评分文件。")
        predictions = {r["audit_unit_id"]: r for r in map(json.loads, outputs.read_bytes().splitlines())}
        refs = {r["audit_unit_id"]:r for r in map(json.loads, gold.read_bytes().splitlines())}
        rows = []
        for item in quality["diagnostics"]:
            if "joint_correct" not in item:
                continue
            uid = item["audit_unit_id"]
            prediction = predictions.get(uid, {})
            rows.append(dict(**item, expected=refs[uid]["label"], expected_scope=refs[uid]["applicability"],
                             applicability=prediction.get("applicability"), reason=prediction.get("reason")))
        save(job/"report.json", dict(id=job.name, completed_at=datetime.now(timezone.utc).isoformat(),
             root_sha256=read(receipt)["root_sha256"], metrics=quality["metrics"], evidence=evidence["metrics"], rows=rows))
    except (OSError, ValueError, KeyError, subprocess.SubprocessError) as exc:
        save(job/"error.json", {"message":"公开评测未完成。"+str(exc)})
    finally:
        with lock:
            current = None


@router.get("")
def status():
    completed = sorted(storage.glob("*/report.json"), reverse=True)
    attempts = sorted(storage.glob("*/started.json"), reverse=True)
    latest = attempts[0].parent if attempts else None
    with lock:
        running = current
    error = None
    if latest and latest.name != running and not (latest/"report.json").exists():
        error = read(latest/"error.json")["message"] if (latest/"error.json").exists() else "上一次评测已中断，可重新运行。"
    return dict(running=running, error=error, report=read(completed[0]) if completed else None)


@router.post("", status_code=202)
def start():
    global current
    with lock:
        if current:
            raise HTTPException(409, "已有公开评测正在运行。")
        job = storage / (datetime.now(timezone.utc).strftime("%Y%m%dT%H%M%S%f")+"-"+uuid4().hex[:8])
        job.mkdir(parents=True)
        save(job/"started.json", {"id":job.name})
        current = job.name
        Thread(target=execute, args=(job,), daemon=True).start()
        return {"id":job.name}
