"""Source-bound package values and certificate rows for F09."""
from typing import Literal
from pydantic import Field
from .b001_facts import Source,StrictModel


class Entry(StrictModel):
    kind: Literal["batch","invalid_batch","interval","lower","upper","spec","mapping"]
    value: str
    other: str | None=None
    source: Source


class SpecPage(StrictModel):
    source: Source
    kind: Literal["package","certificate","unknown"]="unknown"
    entries: list[Entry]=Field(default_factory=list)
    complete: bool=False
    basis: str


def observe(task,facts,rule,quote,kinds):
    if (task["rule_id"],task["rule_version"])!=(rule,"3.0"):
        raise ValueError("unsupported rule")
    evidence=[]
    packs=[]
    certs={}
    contexts=task["metadata"].get("material_context")
    for m,p in zip(task["materials"],facts,strict=True):
        key=m["material_id"],m["page_index"]
        entries=[a for a in p.entries if a.kind in kinds]
        for src,text in [(p.source,p.basis)]+[(a.source,dict(batch="包装批次号",invalid_batch="批次号的非法结构",interval="证明闭区间",lower="区间下限",
                            upper="区间上限",spec="包装规格",mapping="证明型号对应规格")[a.kind]+" "+a.value+
                            (" → "+a.other if a.other is not None else "")) for a in entries]:
            if (src.material_id,src.page_index)!=key:
                raise ValueError("source outside material")
            evidence.append(dict(src.model_dump(exclude_none=True),fact=text,rule_quote=quote))
        if m["role"]=="package_photos":
            packs.append(p)
        if m["role"]=="certificate_pages":
            ctx=contexts.get(key[0]) if isinstance(contexts,dict) else None
            doc=ctx.get("document_id") if isinstance(ctx,dict) else None
            identity=("doc",doc) if isinstance(doc,str) and doc.strip() else ("file",key[0])
            certs.setdefault(identity,[]).append(p)
    return packs,certs,evidence


def component_conflict(task):
    ctx=task["metadata"].get("material_context")
    if not isinstance(ctx,dict):
        return False
    ids=set()
    for material in task["materials"]:
        c=ctx.get(material["material_id"])
        if material["role"] in {"package_photos","certificate_pages"} and isinstance(c,dict):
            token=c.get("component_id")
            if isinstance(token,str) and token:
                ids.add(token)
    return len(ids)>1


def result(label,code,reason,ev):
    return dict(label=label,reason_code=code,reason=reason,evidence=ev,applicability="applicable")
