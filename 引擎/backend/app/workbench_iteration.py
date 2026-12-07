"""Submit one feedback file against the installed baseline and staged repair inputs."""
import json
import os
import subprocess
import sys
from pathlib import Path
from tempfile import mkdtemp
from threading import Lock

from app.cli import runtime

_lock = Lock()


def submit(raw):
    if len(raw) > 2_000_000:
        raise ValueError("反馈文件超过 2 MB")
    packet = json.loads(raw)
    root = runtime.ROOT
    receipt = root / "trust/build.json"
    baseline = json.loads(receipt.read_bytes())
    if not isinstance(packet, dict) or packet.get("base_artifact_sha256") != baseline["root_sha256"]:
        raise ValueError("反馈绑定的基线摘要不符。请核对原反馈包和本工作区的 trust/build.json。")
    source = root / "runtime/iteration-input/repair/tasks.jsonl"
    if not source.is_file():
        raise ValueError("请将反馈集 tasks.jsonl 及相对路径图片放入 runtime/iteration-input/repair。")
    storage = root / "runtime/feedback-iterations"
    storage.mkdir(parents=True, exist_ok=True)
    with _lock:
        job = Path(mkdtemp(prefix="run-", dir=storage))
        feedback = job / "feedback.json"
        feedback.write_bytes(raw)
        env = {k:v for k,v in os.environ.items() if k not in {
            "RULEPILOT_QWEN_CACHE", "DASHSCOPE_API_KEY", "RULEPILOT_QWEN_LIVE"}}
        env.update(RULEPILOT_BUILD_RECEIPT=str(receipt), RULEPILOT_QWEN_LIVE="0")
        command = [sys.executable, "-B", "-X", "utf8", "-m", "app.cli", "iterate",
                   "--base", baseline["path"], "--input", str(source), "--feedback", str(feedback),
                   "--out", str(job / "candidate")]
        process = subprocess.run(command, cwd=root/"backend", env=env, capture_output=True)
        if process.returncode:
            detail = (process.stderr or process.stdout).decode("utf8", errors="replace")
            raise ValueError("候选生成失败：" + detail[-1000:])
        result = json.loads(process.stdout)
        (job/"result.json").write_bytes(process.stdout)
        report = json.loads(Path(result["report"]).read_bytes())
        return {"candidate":result["root_sha256"], "baseline":report["base_artifact_sha256"],
                "action":report["action"], "report":str(Path(result["report"]).relative_to(root)),
                "decisions":[{key:item[key] for key in ("packet_id","decision","reason","rule_citations")}
                             for item in report["decisions"]]}
