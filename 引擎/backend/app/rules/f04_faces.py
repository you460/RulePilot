"""Rule decisions for bounded, captioned surfaces on the supplied pages."""
from app.rules.b001_facts import Source, StrictModel
from .f01_views import cite, result


class Surface(StrictModel):
    kind: str
    boundary: Source
    caption: Source
    model: list[Source]
    serial: list[Source]
    fasteners: list[Source]
    complete: bool


class FacePage(StrictModel):
    source: Source
    surfaces: list[Surface]
    complete: bool


QUOTES = {
    "R019": "主型号标签应位于任务指定的包装正面；仅在背面或侧面出现不满足要求。正面视图未提交按证据不足处理。",
    "R020": "序列号应直接标记或固定在商品本体上。仅出现在外包装或可自由取下的说明纸上不满足要求。",
}


def decide(rule, task, pages):
    if (task["rule_id"], task["rule_version"]) != (rule, "3.0"):
        raise ValueError("unsupported rule")
    model = rule == "R019"
    name = "型号" if model else "序列号"
    wanted = "front" if model else "body"
    evidence = []
    present = seen = incomplete = elsewhere = False
    context = task["metadata"].get("material_context") or {}
    for material, page in zip(task["materials"], pages, strict=True):
        def record(source, fact):
            if (source.material_id, source.page_index) != (material["material_id"], material["page_index"]):
                raise ValueError("source outside material page")
            item = cite(source, fact, QUOTES[rule])
            if item not in evidence:
                evidence.append(item)
        meta = context.get(material["material_id"]) or {}
        declared = meta.get("face_id")
        designated = declared == "front" or meta.get("is_standard_front_view") is True
        relevant = material["role"] in {"package_photos", "product_photos", "instruction_photos", "tag_photos"}
        if not page.complete:
            record(page.source, "页面仍有未识别区域。")
            incomplete |= relevant or (model and designated)
        visible_front = any(s.kind in {"package", "front"} for s in page.surfaces)
        if model and designated and not visible_front:
            incomplete = True
        package_views = [s for s in page.surfaces if s.kind in
                         {"front", "back", "side", "left", "right", "top", "bottom", "package"}]
        for surface in page.surfaces:
            record(surface.caption, f"可见载体标识 {surface.kind}。")
            record(surface.boundary, "该载体的闭合边界。")
            marks = surface.model if model else surface.serial
            for mark in marks:
                record(mark, f"载体区域内可定位{name}字段名称。")
            for fastener in surface.fasteners:
                record(fastener, "固定铭牌边角处可见铆钉。")
            is_target = surface.kind == wanted or (model and designated and surface.kind == "package" and len(package_views) == 1)
            if model and is_target and (not designated or declared not in (None, "front")):
                record(surface.caption, f"图中为正面，但本材料的任务面标识为 {declared}。")
                incomplete = True
                continue
            if model and is_target:
                record(surface.caption, "该包装面与任务指定正面一致。")
            if is_target:
                seen = True
                present |= bool(marks)
                incomplete |= not surface.complete
                if not marks and surface.complete:
                    record(surface.boundary, f"完整检查该区域，未见{name}标记。")
            else:
                elsewhere |= bool(marks)
    if present:
        return result("pass", "mark_on_required_surface", f"{name}位于规定载体。", evidence)
    if not seen:
        code = "designated_front_unconfirmed" if model else "body_unconfirmed"
        reason = "缺少可确认的任务指定正面视图。" if model else "缺少可确认的商品本体视图。"
        return result("ambiguous", code, reason, evidence)
    if incomplete:
        return result("ambiguous", "required_surface_unconfirmed", "规定载体、标记或完整检查范围尚未确认。", evidence)
    code = "mark_elsewhere_only" if elsewhere else "mark_missing"
    return result("reject", code, f"完整规定区域未见{name}。", evidence)

