"""Externalized per-rule parameters, capability-reuse metadata, and versioned pricing."""

PRICING_TABLE_VERSION = "pricing-v1"
PRICING_TABLE = {
    "version": PRICING_TABLE_VERSION,
    "currency": "USD",
    "unit": "per_1k_tokens",
    "models": {
        "local_ocr": {"input": 0.0, "output": 0.0},
        "qwen3.6-plus": {"input": 0.0008, "output": 0.0020},
    },
    "unknown_model_cost": None,
}

# Shared reusable capability descriptions (explainable reuse boundaries for A-REUSE-01/02).
SHARED_CAPABILITIES = {
    "model_normalization": {
        "module": "app.rules.b001_normalization:normalize_model",
        "version": "1.0.0",
        "description": "NFKC + strip + ignore ASCII space/hyphen + Latin casefold; strictly preserves O/0 and I/1.",
    },
    "material_number_format": {
        "module": "app.rules.b001_normalization:valid_material_number",
        "version": "1.0.0",
        "description": "NFKC + strip + exact regex QLAB-[0-9]{6} preserving uppercase prefix.",
    },
    "date_calendar": {
        "module": "app.rules.b001_normalization:parse_date",
        "version": "1.0.0",
        "description": "Strict Gregorian YYYY-MM-DD validation and closed-interval comparison against task.review_date.",
    },
    "evidence_model": {
        "module": "app.rules.b001_facts:Source",
        "version": "1.0.0",
        "description": "Unified source-bound evidence contract (material_id, page_index, bbox, fact, rule_quote).",
    },
    "exact_unit_conversion": {
        "module": "app.rules.f07_units:base_values",
        "version": "1.0.0",
        "description": "Rule-independent exact Fraction unit conversion operator (L/mL, kg/g, cm/mm).",
    },
    "pdf_and_image_loader": {
        "module": "app.cli.media_loader:prepare_material_image",
        "version": "1.0.0",
        "description": "Unified PNG/JPEG/PDF page rendering and cross-platform OCR/VLM input preparation.",
    },
}


def rule_parameters(rule_id: str, rule_version: str) -> dict:
    """Return rule-specific externalized parameters stored inside artifacts/policy/params.json."""
    if rule_id == "B001":
        return {
            "market": "Q",
            "category": "桌面灯",
            "power_mode": "可充电",
            "carrier_threshold_mm": 100 if rule_version == "3.0" else 80,
            "material_number_pattern": "QLAB-[0-9]{6}",
            "date_format": "YYYY-MM-DD",
            "date_interval": "closed",
            "conflict_priority": "special_conflicts_before_general_reject",
        }
    table = {
        "R001": {"requires_outer_package_flag": "has_outer_package", "required_edges": 4},
        "R002": {"declaration_field": "required_faces"},
        "R003": {"declaration_field": "expected_page_count", "page_numbering": "printed_1_to_N"},
        "R004": {"requires_scenario_flag": "uses_tag", "require_same_photo_connection": True},
        "R005": {"declaration_field": "target_field", "require_business_anchor_match": True},
        "R006": {"allowed_source_types": ["photo"], "rejected_source_types": ["design", "render"]},
        "R007": {"declaration_field": "declared_model", "comparison": "model_normalization"},
        "R008": {"declaration_field": "declared_component_models", "comparison": "set_equality"},
        "R009": {"requires_scenario_flag": "independent_sale", "require_unique_serials": True},
        "R010": {"declaration_field": "declared_model", "required_field_name": "主型号"},
        "R011": {"declaration_fields": ["old_model", "declared_model"], "require_1to1_replacement": True},
        "R012": {"forbid_similar_char_substitution": [["0", "O"], ["1", "I"]]},
        "R013": {"material_number_pattern": "QLAB-[0-9]{6}"},
        "R014": {"batch_pattern": "YYYYMMDD-[0-9]{3}", "calendar": "Gregorian"},
        "R015": {"quantity_pattern": "[1-9][0-9]*件", "positive_integer_only": True},
        "R016": {"required_scheme": "https://", "require_nonempty_host": True},
        "R017": {"required_date_fields": ["启用日", "截止日"], "order": "start <= end"},
        "R018": {"language_mode": "双语", "required_pair": ["产品名称", "Product Name"]},
        "R019": {"required_face_id": "front"},
        "R020": {"required_carrier": "product_body"},
        "R021": {"required_same_label_fields": ["型号", "材料编号"]},
        "R022": {"carrier_threshold_mm": 80, "below_allows": "fixed_tag", "at_or_above": "outer_package"},
        "R023": {"protected_fields": ["型号", "材料编号"], "forbid_cut_line_crossing": True},
        "R024": {"require_standard_front_view": True, "max_center_y": 0.5},
        "R025": {"required_shape": "hollow_circle_closed_no_text"},
        "R026": {"required_shape": "closed_triangle_with_single_interior_dot"},
        "R027": {"required_pair": ["circle", "square"], "order": "circle_center_x < square_center_x"},
        "R028": {"color_map": {"蓝版": "blue_dot", "黄版": "yellow_dot"}},
        "R029": {"required_icon": "solid_star", "exact_count": 3, "face_id": "front"},
        "R030": {"require_standard_front_view": True, "min_height_ratio": 1.5},
        "R031": {"required_text": "仅供练习使用", "allow_line_breaks": True},
        "R032": {"conflict_pair": ["仅供室内使用", "适合室外长期放置"]},
        "R033": {"ordered_steps": ["1 连接底座", "2 固定主体", "3 检查连接"]},
        "R034": {"requires_scenario_flag": "can_disassemble_in_storage",
                 "required_phrases": ["使用时不可拆卸", "收纳时可拆卸"]},
        "R035": {"language_phrases": {"中文": ["保持干燥"], "英文": ["Keep dry"], "双语": ["保持干燥", "Keep dry"]}},
        "R036": {"required_phrase": "请勿倒置", "forbidden_negation_drop": ["请倒置", "倒置"]},
        "R037": {"declaration_field": "declared_capacity_ml", "unit_factors": {"L": 1000, "mL": 1}},
        "R038": {"unit_factors": {"kg": 1000, "g": 1}, "constraint": "0 < net <= gross"},
        "R039": {"declaration_field": "declared_height_cm", "unit_factors": {"cm": 1, "mm": 0.1}, "interval": "closed"},
        "R040": {"component_count": 3, "min_percent": 0, "max_percent": 100, "exact_sum": 100},
        "R041": {"unit_factors": {"kg": 1000, "g": 1}, "max_relative_diff": 0.01},
        "R042": {"max_days_after_production": 30, "interval": "closed"},
        "R043": {"required_first_page_field": "材料编号"},
        "R044": {"calendar": "Gregorian", "interval": "closed"},
        "R045": {"declaration_field": "declared_model", "forbid_wildcards": True},
        "R046": {"void_mark_overrides_validity": True},
        "R047": {"declaration_field": "required_document_version", "exact_match": True},
        "R048": {"withdrawal_date_field": "withdrawal_date", "reject_on_or_after": True},
        "R049": {"declaration_field": "declared_material_number", "three_way_match": True},
        "R050": {"declaration_field": "declared_components", "pair_exact_match": True},
        "R051": {"nonnegative_integer_closed_interval": True},
        "R052": {"declaration_field": "declared_model", "model_specific_spec_match": True},
        "R053": {"required_anchor_fields": ["主型号", "材料编号"]},
        "R054": {"same_number_different_contact_conflict": "ambiguous"},
        "R055": {"category": "桌面灯", "power_mode": "可充电", "required_phrase": "充电前阅读说明"},
        "R056": {"declaration_field": "declared_quantity", "trigger_gt": 1, "not_applicable_eq": 1},
        "R057": {"complete_alternatives": ["package_visible", "attached_tag_with_connection"]},
        "R058": {"cutoff_date": "2026-01-01", "before_prefix": "OLD-", "on_or_after_prefix": "NEW-"},
        "R059": {"semantic_gap": "equal_priority_conflict", "conflict_color_values": ["蓝色", "蓝盒", "蓝色练习盒"]},
        "R060": {"semantic_gap": "undefined_small_box_threshold", "allow_non_gap_branches": True},
    }
    return table.get(rule_id, {})


def rule_reuse_metadata(rule_id: str, rule_version: str, deps: list[str]) -> dict:
    """Explain which shared capabilities are reused and what parameters differentiate this rule."""
    reused = ["evidence_model", "pdf_and_image_loader"]
    dep_set = set(deps)
    if "backend/app/rules/b001_normalization.py" in dep_set:
        if rule_id in {"B001", "R007", "R008", "R010", "R011", "R012", "R045", "R050", "R052", "R053"}:
            reused.append("model_normalization")
        if rule_id in {"B001", "R013", "R043", "R049", "R053", "R054"}:
            reused.append("material_number_format")
        if rule_id in {"B001", "R014", "R017", "R042", "R044", "R048", "R058"}:
            reused.append("date_calendar")
    if "backend/app/rules/f07_units.py" in dep_set or rule_id in {"R037", "R038", "R039", "R041"}:
        reused.append("exact_unit_conversion")
    return {
        "reused_capabilities": [
            {"id": cid, **SHARED_CAPABILITIES[cid]} for cid in sorted(set(reused))
        ],
        "rule_parameters": rule_parameters(rule_id, rule_version),
    }
