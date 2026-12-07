"""Evidence on a visible package or tag for the alternative and conflict rules."""
from typing import Literal
from pydantic import Field
from .b001_facts import Source,StrictModel

class Surface(StrictModel):
    source: Source
    carrier: Literal["package","tag"]
    face: str | None=None
    whole: bool=False
    number: Literal["present","absent","unknown"]="unknown"
    number_region: Source | None=None
    link: Literal["attached","detached","unknown"]="unknown"
    link_region: Source | None=None
    rings: list[Source]=Field(default_factory=list)
    marks_complete: bool=False

class BoundaryPage(StrictModel):
    source: Source
    surfaces: list[Surface]=Field(default_factory=list)
    basis: str="无法确认载体或检查范围。"

def result(label,code,reason,evidence,app="applicable"):
    return dict(label=label,reason_code=code,reason=reason,evidence=evidence,applicability=app)

def observations(task,pages,quote):
    contexts=task["metadata"].get("material_context")
    observations=[]
    evidence=[]
    for material,p in zip(task["materials"],pages,strict=True):
        mid=material["material_id"]
        def cite(source,fact):
            if (source.material_id,source.page_index)!=(mid,material["page_index"]):
                raise ValueError("boundary evidence outside source")
            evidence.append(dict(source.model_dump(exclude_none=True),fact=fact,rule_quote=quote))
        ctx=contexts.get(mid) if isinstance(contexts,dict) else None
        if not isinstance(ctx,dict):
            ctx={}
        cite(p.source,p.basis)
        if material["role"] not in {"package_photos","product_photos","tag_photos"}:
            continue
        for s in p.surfaces:
            name="包装" if s.carrier=="package" else "附签"
            if task["rule_id"]=="R057" and s.number=="absent":
                cite(s.source,f"{name}可见范围全部核验，未见材料编号。")
            elif task["rule_id"]=="R059" and s.marks_complete and not s.rings:
                cite(s.source,f"{name}可见面已完整检查，未见空心圆。")
            else:
                cite(s.source,f"已定位{name}可见范围。")
            if s.number_region:
                cite(s.number_region,"材料编号字段及读数。")
            if s.link_region:
                cite(s.link_region,{"attached":"两端连续连接。","detached":"两个自由端及其间断口。","unknown":"连接无法确认。"}[s.link])
            for ring in s.rings:
                cite(ring,"可定位的闭合空心圆。")
            observations.append((s,ctx))
    return observations,evidence
