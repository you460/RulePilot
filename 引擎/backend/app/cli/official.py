"""Read only pinned public sources; execute the original official hash bytes."""
import json
from types import ModuleType
from pathlib import Path
from .runtime import ROOT, RULE_FACTS_CONTRACTS, BuildError, read_bytes, sha

RULE_FILES = {"B001": "01_规则包/基础规则版本.jsonl", "R007": "01_规则包/进阶规则60条.jsonl"}
RULE_FILES["R008"] = RULE_FILES["R007"]
RULE_FILES["R010"] = RULE_FILES["R007"]
RULE_FILES["R013"] = RULE_FILES["R007"]
RULE_FILES["R015"] = RULE_FILES["R007"]
RULE_FILES["R014"] = RULE_FILES["R007"]
RULE_FILES["R019"] = RULE_FILES["R007"]
RULE_FILES["R020"] = RULE_FILES["R007"]
RULE_FILES["R021"] = RULE_FILES["R007"]
RULE_FILES["R005"] = RULE_FILES["R007"]
RULE_FILES["R026"] = RULE_FILES["R007"]
RULE_FILES["R035"] = RULE_FILES["R007"]
RULE_FILES["R041"] = RULE_FILES["R007"]
RULE_FILES["R048"] = RULE_FILES["R007"]
RULE_FILES["R050"] = RULE_FILES["R007"]
RULE_FILES["R018"] = RULE_FILES["R007"]
RULE_FILES["R017"] = RULE_FILES["R007"]
RULE_FILES["R016"] = RULE_FILES["R007"]
RULE_FILES["R009"] = RULE_FILES["R011"] = RULE_FILES["R012"] = RULE_FILES["R007"]
RULE_FILES["R001"] = RULE_FILES["R004"] = RULE_FILES["R007"]
RULE_FILES["R002"] = RULE_FILES["R006"] = RULE_FILES["R007"]
RULE_FILES["R003"] = RULE_FILES["R007"]
RULE_FILES["R060"] = RULE_FILES["R007"]
RULE_FILES["R022"] = RULE_FILES["R007"]
RULE_FILES["R023"] = RULE_FILES["R007"]
RULE_FILES["R024"] = RULE_FILES["R007"]
for rule in RULE_FACTS_CONTRACTS:
    RULE_FILES[rule] = RULE_FILES["R007"]
PINS = {
    RULE_FILES["R007"]: "99c5fa34d548065a2b0740d25f7af27ec294ecf6768b0a4a786e0764a58b8f2a",
    "01_规则包/基础规则版本.jsonl": "7a443749514be3cf71db5469249a587d25bcc4ff4097dd4b0310968c25ab4289",
    "01_规则包/规则总则.md": "2068ae055d2dd745e05de8bf41975babe59612c2dbd7e95d4bf9d4dbd94a86f1",
    "01_规则包/规则口径补充说明.md": "9827b79b0bfd600b2b9f086ab541cdc58bc89de6226b3befe3bb1d156d3bf7df",
    "02_协议与评分/校验工具/artifact_hash.py": "cd2d7b1a3671582a2cc48b2e1e6eeaa2b3977349ecaf36c92433775b52330b18",
}
HASH_PATH = "02_协议与评分/校验工具/artifact_hash.py"

def official_root():
    import os
    env_root = os.environ.get("RULEPILOT_OFFICIAL_ROOT")
    config = json.loads(read_bytes(ROOT / "docs/a1-official-files.json"))
    raw = config["official_root"]
    if raw == "__SET_BY_SETUP_PROJECT__" and env_root:
        return Path(env_root)
    return Path(raw)

def sources():
    root = official_root()
    result = {}
    for name, expected in PINS.items():
        data = read_bytes(root / name)
        if sha(data) != expected:
            raise BuildError("official_source_changed", name)
        result[name] = data
    return result

def hash_tool(data):
    if sha(data) != PINS[HASH_PATH]:
        raise BuildError("official_hash_tool_changed")
    module = ModuleType("rulepilot_cli1_official_hash")
    exec(compile(data, HASH_PATH, "exec"), module.__dict__)
    return module
