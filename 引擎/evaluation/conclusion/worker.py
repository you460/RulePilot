"""Single-plugin offline worker. Read a serialized invocation on stdin."""
import hashlib
import importlib
import json
from pathlib import Path
import sys


def main():
    here = Path(__file__).resolve().parent
    plugin_dir = Path(sys.argv[1]).resolve() if len(sys.argv) > 1 else here
    lock = json.loads((here.parents[1] / "docs/a1-official-files.json").read_bytes())
    prefix = "02_协议与评分/校验工具/"
    official = Path(lock["official_root"]) / prefix
    for name in ("quality.py", "contracts.py", "normalization.py"):
        if hashlib.sha256((official / name).read_bytes()).hexdigest() != lock["entries"][prefix + name]:
            raise ValueError(f"official tool digest mismatch: {name}")
    sys.path[:0] = [str(official), str(plugin_dir)]
    from contracts import strict_loads
    m = json.loads((plugin_dir / "manifest.json").read_bytes())
    module, function = m["entrypoint"].split(":")
    evaluate = getattr(importlib.import_module(module), function)
    args = strict_loads(sys.stdin.buffer.read().decode("utf-8"))
    before = json.dumps(args, sort_keys=True, allow_nan=False)
    report = evaluate(**args)
    if json.dumps(args, sort_keys=True, allow_nan=False) != before:
        return 4
    try:
        data = json.dumps(report, ensure_ascii=False, allow_nan=False).encode("utf-8")
    except (ValueError, TypeError, RecursionError):
        return 3
    sys.stdout.buffer.write(data)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
