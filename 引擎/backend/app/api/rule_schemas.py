"""Online review rule catalog and input field schemas for all RulePilot rules."""
from functools import lru_cache
import json
from pathlib import Path

from app.cli.runtime import ARTIFACT_KEYS, ROOT

ROLE_LABELS = {
    "package_photos": "包装图片",
    "certificate_pages": "证明文件",
    "instruction_photos": "说明书",
    "product_photos": "商品实拍",
    "tag_photos": "附签图片",
}

FACE_OPTIONS = [
    {"value": "front", "label": "正面 (front)"},
    {"value": "back", "label": "背面 (back)"},
    {"value": "left", "label": "左侧面 (left)"},
    {"value": "right", "label": "右侧面 (right)"},
    {"value": "top", "label": "顶面 (top)"},
    {"value": "bottom", "label": "底面 (bottom)"},
]

LANGUAGE_OPTIONS = [
    {"value": "中文", "label": "中文"},
    {"value": "英文", "label": "英文"},
    {"value": "双语", "label": "双语"},
]

COLOR_MODE_OPTIONS = [
    {"value": "", "label": "按图片自动识别"},
    {"value": "color", "label": "彩色照片 (color)"},
    {"value": "grayscale", "label": "黑白照片 (grayscale)"},
]


def _field(key, label, ftype="text", *, required=False, advanced=False,
           placeholder="", options=None, unit="", hint=""):
    item = {
        "key": key,
        "label": label,
        "type": ftype,
        "required": required,
        "advanced": advanced,
    }
    if placeholder:
        item["placeholder"] = placeholder
    if options is not None:
        item["options"] = options
    if unit:
        item["unit"] = unit
    if hint:
        item["hint"] = hint
    return item


def _spec(category, roles, *, fields=(), ctx=("source_type",),
          default_role=None, max_pages=8, supports_annotation=False,
          supports_route_mode=False):
    return {
        "category": category,
        "fields": list(fields),
        "materials": {
            "roles": list(roles),
            "default_role": default_role or roles[0],
            "context_fields": list(ctx),
            "max_pages": max_pages,
        },
        "features": {
            "supports_annotation": supports_annotation,
            "supports_route_mode": supports_route_mode,
        },
    }


RULE_SPECS = {
    "B001": _spec(
        "基础规则",
        ("package_photos", "certificate_pages"),
        fields=(
            _field("market", "销售市场", placeholder="如 Q"),
            _field("category", "商品类别", placeholder="如 桌面灯"),
            _field("power_mode", "供电方式", placeholder="如 可充电"),
            _field("declared_model", "申报型号", placeholder="输入商品型号"),
            _field("package_longest_edge_mm", "包装最长边", "number", unit="毫米", placeholder="未知可留空"),
        ),
        ctx=("source_type",),
        supports_annotation=True,
    ),
    # 视图与载体
    "R001": _spec(
        "视图与载体", ("package_photos",),
        fields=(_field("scenario.has_outer_package", "是否具有外包装", "boolean"),),
        ctx=("source_type", "face_id"),
    ),
    "R002": _spec(
        "视图与载体", ("package_photos",),
        fields=(_field("required_faces", "规定检查面", "string_list", options=FACE_OPTIONS, placeholder="如 front, back"),),
        ctx=("source_type", "face_id"),
    ),
    "R003": _spec(
        "证明与日期", ("certificate_pages",),
        fields=(_field("expected_page_count", "文件规定总页数", "integer", placeholder="如 2"),),
        ctx=("source_type", "document_id"),
    ),
    "R004": _spec(
        "视图与载体", ("package_photos",),
        fields=(
            _field("scenario.uses_tag", "是否使用附签承载字段", "boolean"),
            _field("package_longest_edge_mm", "包装最长边", "number", unit="毫米", placeholder="未知可留空"),
        ),
        ctx=("source_type",),
    ),
    "R005": _spec(
        "视图与载体", ("package_photos",),
        fields=(_field("target_field", "待核验目标字段", placeholder="如 型号、材料编号"),),
        ctx=("source_type", "face_id", "is_standard_front_view"),
    ),
    "R006": _spec("视图与载体", ("package_photos",), ctx=("source_type",)),
    # 型号与标识
    "R007": _spec(
        "型号与标识", ("package_photos",),
        fields=(_field("declared_model", "申报型号", placeholder="如 KT-54"),),
        ctx=("source_type",),
    ),
    "R008": _spec(
        "型号与标识", ("package_photos",),
        fields=(_field("declared_component_models", "申报组件型号清单", "string_list", placeholder="每行或逗号分隔，如 KT735, XR402"),),
        ctx=("source_type",),
    ),
    "R009": _spec(
        "型号与标识", ("product_photos",),
        fields=(
            _field("declared_quantity", "申报数量", "integer", placeholder="如 2"),
            _field("scenario.independent_sale", "是否独立销售", "boolean"),
        ),
        ctx=("source_type", "component_id"),
    ),
    "R010": _spec(
        "型号与标识", ("package_photos",),
        fields=(_field("declared_model", "申报主型号", placeholder="输入申报主型号"),),
        ctx=("source_type", "face_id", "is_standard_front_view"),
    ),
    "R011": _spec(
        "型号与标识", ("package_photos", "certificate_pages"),
        fields=(
            _field("declared_model", "申报新型号", placeholder="输入当前申报型号"),
            _field("old_model", "原件旧型号", placeholder="输入映射旧型号"),
            _field("expected_page_count", "证明规定总页数", "integer", advanced=True, placeholder="选填"),
        ),
        ctx=("source_type", "document_id"),
    ),
    "R012": _spec(
        "型号与标识", ("package_photos",),
        fields=(_field("declared_model", "申报型号", placeholder="注意区分 0/O、1/I 等相似字符"),),
        ctx=("source_type",),
    ),
    "R013": _spec("型号与标识", ("package_photos",), ctx=("source_type",)),
    "R014": _spec("型号与标识", ("package_photos",), ctx=("source_type", "face_id", "is_standard_front_view")),
    "R015": _spec("型号与标识", ("package_photos",), ctx=("source_type",)),
    "R016": _spec("型号与标识", ("package_photos",), ctx=("source_type",)),
    "R017": _spec("型号与标识", ("package_photos",), ctx=("source_type",)),
    "R018": _spec(
        "警示与文案", ("package_photos",),
        fields=(_field("language_mode", "语言模式", "select", options=LANGUAGE_OPTIONS),),
        ctx=("source_type",),
    ),
    # 位置与结构
    "R019": _spec("视图与载体", ("package_photos",), ctx=("source_type", "face_id")),
    "R020": _spec("视图与载体", ("product_photos", "instruction_photos"), ctx=("source_type",)),
    "R021": _spec("视图与载体", ("package_photos",), ctx=("source_type", "face_id", "is_standard_front_view")),
    "R022": _spec(
        "视图与载体", ("package_photos",),
        fields=(_field("package_longest_edge_mm", "包装最长边", "number", unit="毫米", placeholder="如 75"),),
        ctx=("source_type",),
    ),
    "R023": _spec(
        "图形与位置", ("package_photos",),
        fields=(
            _field(
                "opening_cut_lines", "开封切线坐标", "json", advanced=True,
                placeholder='[{"material_id": "page-1", "points": [[0.65, 0.29], [0.65, 0.61]]}]',
                hint="归一化坐标数组，material_id 需与对应材料编号一致",
            ),
        ),
        ctx=("source_type",),
    ),
    # 图形与位置
    "R024": _spec("图形与位置", ("package_photos",), ctx=("source_type", "is_standard_front_view", "face_id")),
    "R025": _spec(
        "图形与位置", ("package_photos",),
        fields=(_field("scenario.declared_mark_type", "申报标志类型", placeholder="如 圆标"),),
        ctx=("source_type", "is_standard_front_view", "face_id"),
    ),
    "R026": _spec("图形与位置", ("package_photos",), ctx=("source_type", "is_standard_front_view", "face_id")),
    "R027": _spec("图形与位置", ("package_photos",), ctx=("source_type", "is_standard_front_view", "face_id")),
    "R028": _spec(
        "图形与位置", ("package_photos",),
        fields=(
            _field("scenario.declared_color_version", "申报颜色版本", placeholder="如 蓝版"),
            _field("declared_color_name", "申报颜色名称", advanced=True, placeholder="选填"),
            _field("image_color_mode", "图片颜色模式", "select", advanced=True, options=COLOR_MODE_OPTIONS),
        ),
        ctx=("source_type",),
    ),
    "R029": _spec("图形与位置", ("package_photos",), ctx=("source_type", "is_standard_front_view", "face_id")),
    "R030": _spec("图形与位置", ("package_photos",), ctx=("source_type", "is_standard_front_view")),
    # 警示与文案
    "R031": _spec("警示与文案", ("package_photos",), ctx=("source_type",)),
    "R032": _spec("警示与文案", ("package_photos",), ctx=("source_type",)),
    "R033": _spec("警示与文案", ("instruction_photos",), ctx=("source_type",)),
    "R034": _spec(
        "警示与文案", ("instruction_photos",),
        fields=(_field("scenario.can_disassemble_in_storage", "收纳时是否可拆卸", "boolean"),),
        ctx=("source_type",),
    ),
    "R035": _spec(
        "警示与文案", ("package_photos",),
        fields=(_field("language_mode", "语言模式", "select", options=LANGUAGE_OPTIONS),),
        ctx=("source_type", "face_id", "is_standard_front_view"),
    ),
    "R036": _spec("警示与文案", ("package_photos",), ctx=("source_type",)),
    # 数值与单位
    "R037": _spec(
        "数值与单位", ("package_photos",),
        fields=(_field("declared_capacity_ml", "申报容量", "number", unit="mL", placeholder="如 500"),),
        ctx=("source_type",),
    ),
    "R038": _spec("数值与单位", ("package_photos",), ctx=("source_type",)),
    "R039": _spec(
        "数值与单位", ("package_photos",),
        fields=(_field("declared_height_cm", "申报可调高度", "number", required=True, unit="厘米", placeholder="如 47"),),
        ctx=("source_type",),
        max_pages=1,
        supports_route_mode=True,
    ),
    "R040": _spec("数值与单位", ("package_photos",), ctx=("source_type",)),
    "R041": _spec("数值与单位", ("package_photos",), ctx=("source_type", "face_id", "is_standard_front_view")),
    "R042": _spec(
        "数值与单位", ("package_photos",),
        fields=(
            _field("declared_use", "申报用途文案", placeholder="输入申报用途"),
            _field("production_date", "生产日期", "date", advanced=True),
        ),
        ctx=("source_type",),
    ),
    # 证明与日期
    "R043": _spec("证明与日期", ("certificate_pages",), ctx=("source_type", "document_id")),
    "R044": _spec("证明与日期", ("certificate_pages",), ctx=("source_type", "document_id")),
    "R045": _spec(
        "证明与日期", ("certificate_pages",),
        fields=(_field("declared_model", "申报型号", placeholder="输入待核验覆盖型号"),),
        ctx=("source_type", "document_id"),
    ),
    "R046": _spec("证明与日期", ("certificate_pages",), ctx=("source_type", "document_id")),
    "R047": _spec(
        "证明与日期", ("certificate_pages",),
        fields=(_field("required_document_version", "指定文件版本", placeholder="如 V2.0"),),
        ctx=("source_type", "document_id"),
    ),
    "R048": _spec(
        "证明与日期", ("certificate_pages",),
        fields=(_field("withdrawal_date", "撤回日期", "date"),),
        ctx=("source_type", "face_id", "is_standard_front_view"),
    ),
    "R049": _spec(
        "证明与日期", ("package_photos", "certificate_pages"),
        fields=(_field("declared_material_number", "申报材料编号", placeholder="如 QLAB-358621"),),
        ctx=("source_type", "document_id"),
    ),
    "R050": _spec(
        "证明与日期", ("certificate_pages",),
        fields=(
            _field(
                "declared_components", "申报套装组件清单", "json", advanced=True,
                placeholder='[{"component_id": "a", "model": "EDU-753"}]',
                hint="数组项含 component_id 与 model",
            ),
            _field("expected_page_count", "证明规定总页数", "integer", advanced=True, placeholder="选填"),
        ),
        ctx=("source_type", "face_id", "is_standard_front_view"),
    ),
    "R051": _spec("证明与日期", ("package_photos", "certificate_pages"), ctx=("source_type",)),
    "R052": _spec(
        "证明与日期", ("package_photos", "certificate_pages"),
        fields=(_field("declared_model", "申报型号", placeholder="输入申报型号"),),
        ctx=("source_type",),
    ),
    "R053": _spec("证明与日期", ("package_photos", "certificate_pages"), ctx=("source_type",)),
    "R054": _spec("证明与日期", ("certificate_pages",), ctx=("source_type", "document_id")),
    # 条件与复合
    "R055": _spec(
        "条件与复合", ("package_photos",),
        fields=(
            _field("category", "商品类别", placeholder="如 桌面灯"),
            _field("power_mode", "供电方式", placeholder="如 可充电"),
        ),
        ctx=("source_type",),
    ),
    "R056": _spec(
        "条件与复合", ("package_photos",),
        fields=(_field("declared_quantity", "申报件数", "integer", placeholder="如 2"),),
        ctx=("source_type",),
    ),
    "R057": _spec(
        "条件与复合", ("package_photos",),
        fields=(_field("required_faces", "规定检查面", "string_list", options=FACE_OPTIONS, placeholder="如 front"),),
        ctx=("source_type", "face_id"),
    ),
    "R058": _spec(
        "条件与复合", ("package_photos",),
        fields=(_field("production_date", "生产日期", "date"),),
        ctx=("source_type",),
    ),
    "R059": _spec(
        "条件与复合", ("package_photos",),
        fields=(
            _field("declared_color_name", "申报颜色名称", placeholder="输入颜色名称"),
            _field("scenario.is_practice_box", "是否练习盒场景", "boolean"),
        ),
        ctx=("source_type", "face_id"),
    ),
    "R060": _spec(
        "条件与复合", ("package_photos",),
        fields=(
            _field("package_longest_edge_mm", "包装最长边", "number", unit="毫米", placeholder="如 90"),
            _field("scenario.is_practice_box", "是否练习盒场景", "boolean"),
            _field("required_faces", "规定检查面", "string_list", advanced=True, options=FACE_OPTIONS),
        ),
        ctx=("source_type", "face_id", "is_standard_front_view"),
    ),
}


@lru_cache(maxsize=1)
def _public_example_rules():
    try:
        official_root = Path(json.loads((ROOT / "docs/a1-official-files.json").read_bytes())["official_root"])
        path = official_root / "03_公开开发集/inputs/audit_inputs.jsonl"
        if not path.is_file():
            return frozenset()
        rules = set()
        for line in path.read_bytes().splitlines():
            if line.strip():
                rules.add(json.loads(line)["rule_id"])
        return frozenset(rules)
    except Exception:
        return frozenset()


def catalog():
    """Return online review catalog grounded in built artifacts and ARTIFACT_KEYS."""
    engine_root = ROOT / "artifacts/engine"
    built = {}
    if engine_root.is_dir():
        for path in sorted(engine_root.glob("*/*/rules/record.json")):
            record = json.loads(path.read_bytes())
            rid = record["rule_id"]
            ver = record["version"]
            entry = built.setdefault(rid, {"versions": [], "title": record.get("title", rid), "rule_text": record.get("rule_text", "")})
            if ver not in entry["versions"]:
                entry["versions"].append(ver)
            # Prefer latest version's title/text
            entry["title"] = record.get("title", entry["title"])
            entry["rule_text"] = record.get("rule_text", entry["rule_text"])

    public_rules = _public_example_rules()
    all_ids = sorted(set(RULE_SPECS) | set(built), key=lambda x: (0 if x == "B001" else 1, x))
    items = []
    for rid in all_ids:
        info = built.get(rid)
        versions = sorted(info["versions"]) if info else []
        executable_versions = [v for v in versions if (rid, v) in ARTIFACT_KEYS]
        supported = bool(executable_versions)
        unsupported_reason = None
        if not info:
            unsupported_reason = "该规则尚未在当前工作区完成构建。"
        elif not executable_versions:
            unsupported_reason = "该规则版本未登记在当前正式执行器中。"

        spec = RULE_SPECS.get(rid) or _spec("其他规则", ("package_photos",))
        items.append({
            "rule_id": rid,
            "title": info["title"] if info else rid,
            "rule_text": info["rule_text"] if info else "",
            "category": spec["category"],
            "versions": executable_versions if supported else versions,
            "default_version": "3.1" if "3.1" in executable_versions else (executable_versions[-1] if executable_versions else "3.0"),
            "supported": supported,
            "unsupported_reason": unsupported_reason,
            "has_public_example": rid in public_rules,
            "fields": spec["fields"],
            "materials": {
                **spec["materials"],
                "role_labels": {r: ROLE_LABELS.get(r, r) for r in spec["materials"]["roles"]},
            },
            "features": spec["features"],
        })
    return items
