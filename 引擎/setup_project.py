"""Create an independent deployment from the submission, with local official-file paths."""
import argparse
import hashlib
import json
import os
from pathlib import Path
import shutil
import subprocess
import sys


from time import perf_counter_ns


def main():
    ap = argparse.ArgumentParser(description=__doc__)
    ap.add_argument("--official", type=Path, required=True)
    ap.add_argument("--out", type=Path, required=True)
    args = ap.parse_args()
    source = Path(__file__).resolve().parent
    official = args.official.resolve(strict=True)
    dest = args.out.resolve()
    if dest.exists() or any(dest.is_relative_to(p) for p in (source, official)):
        ap.error("请选择源码和官方资料包以外的全新目录")
    manifest = json.loads((source/"files.sha256.json").read_bytes())
    for rel, digest in manifest.items():
        p = (source/rel).resolve(strict=True)
        if not p.is_relative_to(source) or hashlib.sha256(p.read_bytes()).hexdigest() != digest:
            raise ValueError("文件摘要不符 " + rel)
    dest.mkdir(parents=True)
    for rel in manifest:
        if rel.startswith(("artifacts/", "examples/", "trust/")) and rel != "trust/config.json":
            continue
        target = dest/rel
        target.parent.mkdir(parents=True, exist_ok=True)
        shutil.copyfile(source/rel, target)
    lock = dest/"docs/a1-official-files.json"
    data = json.loads(lock.read_bytes())
    data["official_root"] = str(official)
    lock.write_text(json.dumps(data, ensure_ascii=False, indent=2), "utf8")
    rules = [official/"01_规则包"/name for name in ("基础规则版本.jsonl","进阶规则60条.jsonl")]
    rule_input = dest/"rules.jsonl"
    rule_input.write_bytes(b"\n".join(p.read_bytes().strip() for p in rules)+b"\n")
    env = dict(os.environ)
    env.pop("RULEPILOT_QWEN_LIVE", None)
    cmd = [sys.executable, "-E", "-s", "-B", "-X", "utf8", "-m", "build_timing", "build",
           "--rules", rule_input, "--config", dest/"trust/config.json", "--out", dest/"artifacts"]
    started_ns = perf_counter_ns()
    result = subprocess.run(cmd, cwd=dest/"backend", env=env, stdout=subprocess.PIPE, check=True)
    elapsed_ns = perf_counter_ns() - started_ns
    files = [f for f in (dest/"artifacts").rglob("*") if f.is_file()]
    report = dict(root_sha256=json.loads(result.stdout)["root_sha256"], build_elapsed_ns=elapsed_ns,
                  artifact_files=len(files), artifact_bytes=sum(f.stat().st_size for f in files))
    (dest/"trust/build_resources.json").write_text(json.dumps(report,indent=2),"utf8")
    (dest/"trust/build.json").write_bytes(result.stdout)
    print("重建完成", len(json.loads(result.stdout)["artifact_versions"]), dest)

if __name__ == "__main__":
    main()
