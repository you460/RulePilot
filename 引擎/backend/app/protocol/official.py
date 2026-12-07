"""Read original official files, never vendor or patch their contents."""
import hashlib
import json
from pathlib import Path
from types import ModuleType
from functools import lru_cache
from .errors import ProtocolError

PROJECT = Path(__file__).resolve().parents[3]
SCHEMAS = {name: f"02_协议与评分/{name}.schema.json"
           for name in ("input", "output", "annotation_task", "annotation", "feedback")}
CONTRACTS = "02_协议与评分/校验工具/contracts.py"


def _read_original(relative):
    # Fixed file allowlist, not a general-purpose file reader or A2 sandbox.
    if relative not in (*SCHEMAS.values(), CONTRACTS):
        raise ProtocolError("source", "Official file is not allowlisted")
    import os
    record = json.loads((PROJECT / "docs/a1-official-files.json").read_text(encoding="utf-8"))
    raw_root = record["official_root"]
    if raw_root == "__SET_BY_SETUP_PROJECT__" and os.environ.get("RULEPILOT_OFFICIAL_ROOT"):
        raw_root = os.environ["RULEPILOT_OFFICIAL_ROOT"]
    path = Path(raw_root) / relative
    try:
        data = path.read_bytes()
    except OSError as exc:
        raise ProtocolError("source", f"Official file unavailable: {relative}") from exc
    if hashlib.sha256(data).hexdigest() != record["entries"][relative]:
        raise ProtocolError("source", f"Official file hash changed: {relative}")
    return data, path


@lru_cache(maxsize=1)
def contracts():
    data, path = _read_original(CONTRACTS)
    module = ModuleType("rulepilot_official_contracts_1_3_1")
    module.__file__ = str(path)
    # Execute the verified original bytes without writing __pycache__ in the official package.
    exec(compile(data, str(path), "exec"), module.__dict__)
    return module


def schema(name):
    if name not in SCHEMAS:
        raise ProtocolError("source", "Unknown schema name")
    data, _ = _read_original(SCHEMAS[name])
    return contracts().strict_loads(data.decode("utf-8"))
