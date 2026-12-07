"""Measure the center of a bounded badge relative to the visible display face."""
from .f04_geometry import BadgePage, check, cite, finish

QUOTE = "指定标准正视图中，练习标志的中心点须位于展示面上半区，正好在水平中线允许。非标准正视图不足以判定比例时判为 ambiguous。"


def evaluate(task, facts):
    check(task, "R024")
    contexts = task["metadata"].get("material_context")
    evidence, measurements = [], []
    for page, material in zip(facts, task["materials"], strict=True):
        context = contexts.get(page.source.material_id) if isinstance(contexts, dict) else None
        if material["role"] not in {"package_photos", "product_photos"}:
            continue
        if not isinstance(context, dict) or context.get("is_standard_front_view") is not True:
            cite(evidence, page.source, "该材料未被指定为标准正视图。", QUOTE)
            continue
        if not page.badge or not page.face:
            cite(evidence, page.source, "标准正视图中的展示面或标志边界未确认。", QUOTE)
            continue
        cite(evidence, page.face, f"展示面上下沿纵坐标之和为 {page.face_y_sum} px。", QUOTE)
        cite(evidence, page.badge, f"练习标志上下沿纵坐标之和为 {page.badge_y_sum} px。", QUOTE)
        measurements.append(page.badge_y_sum <= page.face_y_sum)
    if False in measurements:
        result = ("reject", "below_midline", "练习标志中心落在展示面水平中线下方。")
    elif measurements:
        result = ("pass", "upper_half", "标志中心位于展示面上半区或水平中线上。")
    else:
        result = ("ambiguous", "view_unconfirmed", "缺少标准正视图上的可靠位置测量。")
    return finish(result, evidence)


def readiness():
    src = dict(material_id="probe", page_index=1)
    task = dict(rule_id="R024", rule_version="3.0", materials=[dict(src,role="package_photos")],
                metadata=dict(material_context={"probe":dict(is_standard_front_view=True)}))
    page = BadgePage(source=src, face=src, badge=src, badge_y_sum=20, face_y_sum=20)
    assert evaluate(task,[page])["label"] == "pass"
