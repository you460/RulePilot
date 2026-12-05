"""Page-local geometric evidence for F05. A view never borrows icons from another."""
from typing import Literal

from app.rules.b001_facts import Source, StrictModel


class Icon(StrictModel):
    kind: Literal["ring", "inscribed", "disk", "arc", "square", "star", "void_star", "outline_star"]
    source: Source
    detail: Source | None = None


class ShapePage(StrictModel):
    source: Source
    face: Literal["front", "back", "package", "unknown"]
    complete: bool
    icons: list[Icon]
    basis: str


NAMES = {"ring":"闭合空心圆，内部空白", "inscribed":"闭合圆内有文字", "disk":"实心圆",
         "arc":"开放圆弧", "square":"方标", "star":"实心五角星", "void_star":"有作废标识的实心星",
         "outline_star":"空心五角星"}


def result(label, code, reason, evidence, applicability="applicable"):
    return dict(label=label, applicability=applicability, reason_code=code, reason=reason, evidence=evidence)


def evaluate_views(task, pages, rule, quote, classify):
    if (task["rule_id"], task["rule_version"]) != (rule, "3.0"):
        raise ValueError("unsupported rule")
    evidence, decisions = [], []
    for mat, page in zip(task["materials"], pages, strict=True):
        def cite(src, text):
            if (src.material_id, src.page_index) != (mat["material_id"], mat["page_index"]):
                raise ValueError("shape outside source page")
            entry = dict(src.model_dump(exclude_none=True), fact=text, rule_quote=quote)
            if entry not in evidence:
                evidence.append(entry)
        if mat["role"] != "package_photos":
            continue
        cite(page.source, page.basis)
        meta = task["metadata"]
        context = meta.get("material_context") if isinstance(meta, dict) else None
        entry = context.get(mat["material_id"]) if isinstance(context, dict) else None
        ctx = entry if isinstance(entry, dict) else {}
        if rule != "R025" and ((context is not None and not isinstance(context, dict))
                               or (entry is not None and not isinstance(entry, dict))):
            continue
        face_id = ctx.get("face_id")
        if rule != "R025":
            flag = ctx.get("is_standard_front_view")
            if (face_id is not None and not isinstance(face_id,str)) or (flag is not None and type(flag) is not bool):
                continue
            if page.face == "back" or face_id not in (None, "front"):
                continue
            if rule == "R027" and (ctx.get("is_standard_front_view") is False or
                    not (face_id == "front" or ctx.get("is_standard_front_view") is True)):
                continue
            if page.face != "front" and not (page.face == "package" and face_id == "front"):
                continue
        if page.face == "unknown":
            decisions.append(("ambiguous","view_unconfirmed","包装检查面无法定位。"))
            continue
        for icon in page.icons:
            cite(icon.source, NAMES[icon.kind])
            if icon.detail:
                cite(icon.detail, "星形所在独立标签的作废文字。" if icon.kind == "void_star" else "圆内可辨文字。")
        decisions.append(classify(page))
    determinate = {d[0] for d in decisions if d[0] != "ambiguous"}
    if determinate == {"pass","reject"} and rule != "R025":
        return result("ambiguous","view_conflict","多个目标正面给出相互冲突的可判定结果。",evidence)
    if rule == "R025" and not any(d[0]=="pass" for d in decisions) and any(d[0]=="ambiguous" for d in decisions):
        return result("ambiguous","circle_unconfirmed","部分包装区域无法核查圆标。",evidence)
    for label in ("pass","reject","ambiguous"):
        for decision in decisions:
            if decision[0] == label:
                return result(*decision,evidence)
    return result("ambiguous","view_unconfirmed","缺少可辨的规定包装视图。",evidence)

