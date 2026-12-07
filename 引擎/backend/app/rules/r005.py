"""R005 links distinct views by a second business field on the same record."""
from typing import Literal

from app.rules.b001_facts import Source, StrictModel

QUOTE = "待核验字段在主视图被可见遮挡物覆盖时，须提供同一字段无遮挡的补充视图。"
NAMES = {"型号": "model", "材料编号": "material_number"}


class Field(StrictModel):
    status: Literal["clear", "covered", "unknown"]
    source: Source
    value: str | None = None
    mask: Source | None = None


class PackageView(StrictModel):
    source: Source
    fields: dict[str, Field]


def evaluate(task, facts):
    if (task["rule_id"], task["rule_version"]) != ("R005", "3.0"):
        raise ValueError("unsupported rule")
    metadata = task["metadata"]
    key = NAMES.get(metadata.get("target_field"))
    anchor = "material_number" if key == "model" else "model"
    context = metadata.get("material_context", {})
    members = {(m["material_id"], m["page_index"]): m for m in task["materials"]}
    evidence = []
    primary = []
    possible = []
    views = []
    for page in facts:
        src = page.source
        m = members[src.material_id, src.page_index]
        if m["role"] not in {"product_photos", "package_photos", "certificate_pages"}:
            continue
        ctx = context.get(src.material_id, {})
        views.append(page)
        if ctx.get("is_standard_front_view") is True or ctx.get("face_id") == "front":
            primary.append(page)
        elif not ctx.get("face_id") and ctx.get("is_standard_front_view") is not False:
            possible.append(page)
        def cite(ref, text):
            if (ref.material_id, ref.page_index) != (src.material_id, src.page_index):
                raise ValueError("field outside source page")
            evidence.append(dict(ref.model_dump(exclude_none=True), fact=text, rule_quote=QUOTE))
        cite(src, "检查包装视图及可定位的标签区域。")
        for name, f in page.fields.items():
            title = next(k for k,v in NAMES.items() if v == name)
            fact = f"定位“{title}”字段。"
            if f.value:
                fact += f"型号比较用规范值为 {f.value}。" if name == "model" else f"读数为 {f.value}。"
            cite(f.source, fact)
            if f.mask:
                cite(f.mask, f"“{title}”值区存在可见遮挡。")

    def result(label, code, reason, applicable="applicable"):
        return dict(label=label, applicability=applicable, reason_code=code, reason=reason, evidence=evidence)

    def status(page, field):
        f = page.fields.get(field)
        return f.status if f else "unknown"

    blocked = [p for p in primary if status(p, key) == "covered"]
    uncertain = not primary or any(status(p, key) == "unknown" for p in primary) or bool(possible)
    for main in blocked:
        unresolved = False
        for other in views:
            if other is main:
                continue
            contexts = [context.get(p.source.material_id, {}) for p in (main, other)]
            ids = [c.get("component_id") for c in contexts]
            if all(ids) and ids[0] != ids[1]:
                continue
            if all(status(p, anchor) == "clear" for p in (main, other)):
                if main.fields[anchor].value != other.fields[anchor].value:
                    continue
                if status(other, key) == "covered":
                    continue
                if status(other, key) == "clear":
                    break
            unresolved = True
        else:
            if not unresolved:
                return result("reject", "no_clear_corresponding_view", "主视图目标值被遮挡，未发现同一对象同一字段的无遮挡补图。")
            uncertain = True
    if uncertain:
        return result("ambiguous", "view_link_unconfirmed", "主视图、目标值的可见性或跨图业务标识不足以确认。",
                      "applicable" if blocked else "unknown")
    if blocked:
        return result("pass", "clear_corresponding_view", "另一视图显示同名无遮挡字段，两图同标签内的另一业务标识一致。")
    return result("pass", "clear_primary_field", "主视图目标值可见且清晰，已完成遮挡检查，无须补图。")


def readiness():
    ref = Source(material_id="probe", page_index=1)
    task = dict(rule_id="R005", rule_version="3.0", materials=[dict(material_id="probe", page_index=1, role="package_photos")],
                metadata=dict(target_field="型号", material_context={"probe": {"face_id": "front"}}))
    page = PackageView(source=ref, fields={"model": Field(status="covered", source=ref, mask=ref)})
    if evaluate(task, [page])["label"] != "reject":
        raise ValueError("R005 readiness failed")
