"""Page-bound observations shared by the two F01 evidence checks."""
from app.rules.b001_facts import Source, StrictModel


class Reading(StrictModel):
    source: Source
    key: str
    raw: str
    value: str | None = None


class View(StrictModel):
    source: Source
    faces: list[Reading]
    fields: list[Reading]
    faces_complete: bool
    fields_complete: bool


def bound_views(task, facts):
    context = task["metadata"].get("material_context") or {}
    for mat, view in zip(task["materials"], facts, strict=True):
        identity = (mat["material_id"], mat["page_index"])
        for ref in [view.source, *(r.source for r in view.faces + view.fields)]:
            if (ref.material_id, ref.page_index) != identity:
                raise ValueError("view outside source material")
        info = context.get(mat["material_id"]) or {}
        yield view, info.get("source_type", "unknown"), info.get("face_id")


def cite(source, text, quote):
    return dict(source.model_dump(exclude_none=True), fact=text, rule_quote=quote)


def result(label, code, reason, evidence):
    return dict(label=label, applicability="applicable", reason_code=code, reason=reason, evidence=evidence)
