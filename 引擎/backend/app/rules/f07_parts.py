"""Page-bound printed ingredient percentages and date declarations."""
from pydantic import Field
from .b001_facts import Source,StrictModel


class Part(StrictModel):
    name: str
    percent: str | None
    source: Source


class PartsPage(StrictModel):
    source: Source
    parts: list[Part] = Field(default_factory=list)
    complete: bool = False
    production: str | None = None
    date_ref: Source | None = None
    claim: Source | None = None
    basis: str


def result(label,code,reason,ev,app="applicable"):
    return dict(label=label,reason_code=code,reason=reason,evidence=ev,applicability=app)


def cited(task,facts,rule,quote):
    if (task["rule_id"],task["rule_version"])!=(rule,"3.0"):
        raise ValueError("unsupported rule")
    pages=[]
    ev=[]
    for m,p in zip(task["materials"],facts,strict=True):
        key=(m["material_id"],m["page_index"])
        refs=[(p.source,p.basis)]
        if rule=="R040":
            refs.extend((a.source,a.name+" "+(a.percent+"%" if a.percent is not None else "比例未知")) for a in p.parts)
        else:
            if p.date_ref:
                refs.append((p.date_ref,"生产日期字段："+str(p.production or "未确认")))
            if p.claim:
                refs.append((p.claim,"图中声明生产后30天内用于练习。"))
        for ref,text in refs:
            if (ref.material_id,ref.page_index)!=key:
                raise ValueError("source outside material")
            ev.append(dict(ref.model_dump(exclude_none=True),fact=text,rule_quote=quote))
        roles={"package_photos"} if rule=="R040" else {"package_photos","instruction_photos"}
        if m["role"] in roles:
            pages.append(p)
    return pages,ev
