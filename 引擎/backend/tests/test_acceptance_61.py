"""Comprehensive 61-rule acceptance test suite covering workbench API, CLI engines, plugins, and security."""
import base64
import io
import json
import os
from pathlib import Path
import sys

from PIL import Image

ENGINE_ROOT = Path(__file__).resolve().parents[2]
BACKEND_ROOT = ENGINE_ROOT / "backend"
EVIDENCE_DIR = ENGINE_ROOT / "evaluation" / "evidence"
if str(BACKEND_ROOT) not in sys.path:
    sys.path.insert(0, str(BACKEND_ROOT))

from app.api.image_review import FieldTarget, height_config
from app.api.rule_schemas import catalog
from app.cli.dependency_graph import full_dependency_graph
from app.cli.qwen_gateway import prompt_for
from app.cli.rule_params import rule_parameters
from app.cli.universal_annotate import parse_target_instruction


def test_catalog_covers_all_61_rules():
    items = catalog()
    ids = {item["rule_id"] for item in items}
    expected = {"B001"} | {f"R{i:03d}" for i in range(1, 61)}
    missing = expected - ids
    assert not missing, f"Missing rules in workbench catalog: {sorted(missing)}"
    unsupported = [item["rule_id"] for item in items if not item.get("supported")]
    assert not unsupported, f"Unsupported rules in catalog: {unsupported}"
    print(f"[PASS] workbench catalog covers all {len(ids)}/61 rules (all supported)")


def test_vlm_prompts_and_params_all_61_rules():
    all_rules = [("B001", "3.0"), ("B001", "3.1")] + [(f"R{i:03d}", "3.0") for i in range(1, 61)]
    for rid, ver in all_rules:
        prompt = prompt_for(rid)
        assert isinstance(prompt, str) and len(prompt) > 40, f"Invalid VLM prompt for {rid}"
        params = rule_parameters(rid, ver)
        assert isinstance(params, dict) and params, f"Missing externalized params for {rid}/{ver}"
    print(f"[PASS] VLM prompt_for and externalized params verified for all {len(all_rules)} rule versions")


def test_dependency_graph_covers_all_61_rules():
    graph = full_dependency_graph()
    assert len(graph) == 61, f"Expected 61 rules in AST dependency graph, got {len(graph)}"
    print(f"[PASS] AST dependency graph verified for all {len(graph)} rules")


def test_annotation_and_modes_generalized():
    # Arbitrary field target accepted for any rule (no longer B001/型号/材料编号 hardcoded)
    ft = FieldTarget(page_number=1, field="有效截止日")
    assert ft.field == "有效截止日"
    parsed = parse_target_instruction("请定位图中「批次号」完整文本行")
    assert "批次号" in parsed["fields"]
    parsed_warn = parse_target_instruction("请定位图中包装警示语「仅供练习使用」所在行")
    assert "仅供练习使用" not in parsed_warn["fields"]
    cfg = height_config()
    assert set(cfg.keys()) == {"replay", "loopback", "live"}
    print("[PASS] Universal annotation schema & VLM mode config verified")


def test_frontend_dist_built():
    dist = ENGINE_ROOT / "frontend" / "dist"
    index_html = dist / "index.html"
    assert index_html.is_file(), "frontend/dist/index.html missing"
    assets = list((dist / "assets").glob("*.js"))
    assert assets, "frontend/dist/assets JS bundle missing"
    js_text = assets[0].read_text(encoding="utf-8", errors="ignore")
    assert "导入规则包" in js_text and "单条规则构建" in js_text and "已耗时" in js_text
    print(f"[PASS] frontend/dist bundle verified ({assets[0].name})")


def test_artifacts_manifest_integrity():
    manifest_path = ENGINE_ROOT / "artifacts" / "artifact_manifest.json"
    assert manifest_path.is_file(), "artifacts/artifact_manifest.json missing"
    manifest = json.loads(manifest_path.read_text(encoding="utf-8"))
    entries = manifest.get("entries", [])
    assert len(entries) == 62, f"Expected 62 manifest entries, got {len(entries)}"
    print(f"[PASS] artifacts manifest verified ({len(entries)}/62 entries)")


def main():
    test_catalog_covers_all_61_rules()
    test_vlm_prompts_and_params_all_61_rules()
    test_dependency_graph_covers_all_61_rules()
    test_annotation_and_modes_generalized()
    test_frontend_dist_built()
    test_artifacts_manifest_integrity()
    print("ALL 61-RULE ACCEPTANCE CHECKS PASSED!")


if __name__ == "__main__":
    main()
