"""Certificate facts anchored to one visible record per page."""
from typing import Literal
from pydantic import Field
from .b001_facts import Source,StrictModel
from .r048 import DateField


class Mark(StrictModel):
    state: Literal["void","active","uncertain"]
    source: Source
    text: str


class StatusPage(StrictModel):
    source: Source
    identified: bool=False
    complete: bool=False
    dates: list[DateField]=Field(default_factory=list)
    marks: list[Mark]=Field(default_factory=list)
    basis: str


def observations(task,facts,rule,quote):
    if (task["rule_id"],task["rule_version"])!=(rule,"3.0"):
        raise ValueError("unsupported rule")
    groups={}
    evidence=[]
    contexts=task["metadata"].get("material_context")
    for m,p in zip(task["materials"],facts,strict=True):
        key=(m["material_id"],m["page_index"])
        refs=[(p.source,p.basis)]
        if rule=="R044":
            refs.extend((v.source,v.name+"："+(v.value or "未确认")+"。"+v.basis) for v in p.dates)
        else:
            refs.extend((v.source,"证明内的状态读数："+v.text) for v in p.marks)
        for src,text in refs:
            if (src.material_id,src.page_index)!=key:
                raise ValueError("source outside material")
            evidence.append(dict(src.model_dump(exclude_none=True),fact=text,rule_quote=quote))
        if m["role"]=="certificate_pages":
            ctx=contexts.get(key[0]) if isinstance(contexts,dict) else None
            doc=ctx.get("document_id") if isinstance(ctx,dict) else None
            identity=("doc",doc) if isinstance(doc,str) and doc.strip() else ("file",key[0])
            groups.setdefault(identity,[]).append(p)
    return groups,evidence


def result(label,code,reason,ev):
    return dict(label=label,reason_code=code,reason=reason,evidence=ev,applicability="applicable")
