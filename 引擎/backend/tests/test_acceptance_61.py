"""Comprehensive 61-rule acceptance test suite covering workbench API, CLI engines, plugins, and security."""
import base64
import io
import json
import os
from pathlib import Path
import sys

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


def test_generic_vlm_fallback_all_51_rules():
    import hashlib
    import tempfile
    from app.cli.qwen_gateway import cache_name
    from app.cli.qwen_generic import DEDICATED_VISION_RULES, corroborate_generic
    from app.cli.runtime import RULE_PAIRS

    all_rules = sorted({r for r, _ in RULE_PAIRS.values()})
    generic_rules = [r for r in all_rules if r not in DEDICATED_VISION_RULES]
    assert len(DEDICATED_VISION_RULES) == 10 and len(generic_rules) == 51
    model = "qwen3.6-plus"
    img_sha = hashlib.sha256(b"acceptance-test-image").hexdigest()
    mat = {"material_id": "m1", "page_index": 1, "role": "package_photos", "relative_path": "a.png", "media_type": "image/png"}
    local_amb = {"label": "ambiguous", "reason_code": "ambiguous"}

    with tempfile.TemporaryDirectory() as td:
        job = {"vision_model": model, "vision_rules": all_rules, "qwen_cache": td}

        def put(rule, ans):
            fn = cache_name(model, prompt_for(rule), img_sha)
            rec = {
                "model": model,
                "image_sha256": img_sha,
                "response": {
                    "id": "req-acc",
                    "choices": [{"finish_reason": "stop", "message": {"content": json.dumps(ans, ensure_ascii=False)}}],
                },
            }
            (Path(td) / fn).write_text(json.dumps(rec, ensure_ascii=False), encoding="utf-8")

        put("R008", {
            "carrier": "outer_package", "complete": True, "occluded": False,
            "fields": [{"name": "组件型号", "value": "A-1", "box": [100, 100, 300, 150]}],
            "warnings": [], "symbols": [], "verdict_hint": "ambiguous", "reason": "可见组件型号A-1",
        })
        t_r008 = {"audit_unit_id": "u-r008", "sample_id": "s1", "rule_id": "R008", "rule_version": "3.0",
                  "review_date": "2026-01-01", "metadata": {"declared_component_models": ["A-1"]}, "materials": [mat]}
        res = corroborate_generic(t_r008, [], local_amb, [{"sha256": img_sha}], job, "v1", "tr-r008")
        assert res is not None and res[0]["label"] == "pass" and res[2] == "structured_fact_reeval"

        for r in generic_rules:
            put(r, {
                "carrier": "outer_package", "complete": True, "occluded": False,
                "fields": [{"name": "核验要素", "value": "完整清晰", "box": [10, 10, 500, 200]}],
                "warnings": [], "symbols": ["外包装正视图完整"],
                "verdict_hint": "pass", "reason": "完整且清晰满足规则要求",
            })
            t = {"audit_unit_id": f"u-{r}", "sample_id": "s1", "rule_id": r, "rule_version": "3.0",
                 "review_date": "2026-01-01", "metadata": {}, "materials": [mat]}
            out = corroborate_generic(t, [], local_amb, [{"sha256": img_sha}], job, "v1", f"tr-{r}")
            assert out is not None and out[0]["label"] in ("pass", "reject"), f"Failed generic VLM fallback for {r}"

        put("R019", {
            "carrier": "outer_package", "complete": True, "occluded": True,
            "fields": [{"name": "正面", "value": "被遮挡"}], "warnings": [], "symbols": [],
            "verdict_hint": "reject", "reason": "遮挡",
        })
        t_occ = {"audit_unit_id": "u-occ", "sample_id": "s1", "rule_id": "R019", "rule_version": "3.0",
                 "review_date": "2026-01-01", "metadata": {}, "materials": [mat]}
        assert corroborate_generic(t_occ, [], local_amb, [{"sha256": img_sha}], job, "v1", "tr-occ") is None
    print(f"[PASS] Generic VLM fallback & occlusion guard verified for all {len(generic_rules)}/51 rules")


def main():
    test_catalog_covers_all_61_rules()
    test_vlm_prompts_and_params_all_61_rules()
    test_dependency_graph_covers_all_61_rules()
    test_annotation_and_modes_generalized()
    test_frontend_dist_built()
    test_artifacts_manifest_integrity()
    test_generic_vlm_fallback_all_51_rules()
    print("ALL 61-RULE ACCEPTANCE CHECKS PASSED!")


if __name__ == "__main__":
    main()
