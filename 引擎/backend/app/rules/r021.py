"""R021 compares field membership within visible label boundaries."""
from typing import Literal

from app.rules.b001_facts import Source, StrictModel

QUOTE = "“型号”和“材料编号”须位于同一张具有可辨认边界的标签中。分散在两张标签上，即使同框也不满足要求。"


class LabelField(StrictModel):
    name: Literal["型号","材料编号"]
    source: Source
    boundary: Source | None


class LabelPage(StrictModel):
    source: Source
    fields: list[LabelField]
    complete: bool
    basis: str


def disjoint(groups):
    first,second=(key[2] for key in groups)
    return (first[2]<=second[0] or second[2]<=first[0] or
            first[3]<=second[1] or second[3]<=first[1])


def evaluate(task, facts):
    if (task["rule_id"],task["rule_version"]) != ("R021","3.0"):
        raise ValueError("unsupported rule")
    members={(m["material_id"],m["page_index"]) for m in task["materials"]}
    evidence=[]
    def cite(src,text):
        if (src.material_id,src.page_index) not in members:
            raise ValueError("source outside task")
        item=dict(src.model_dump(exclude_none=True),fact=text,rule_quote=QUOTE)
        if item not in evidence:
            evidence.append(item)

    decisions=[]
    for page in facts:
        groups={}
        for field in page.fields:
            cite(field.source,f"定位到“{field.name}”字段。")
            if field.boundary:
                src=field.boundary
                if (src.material_id,src.page_index)!=(field.source.material_id,field.source.page_index):
                    raise ValueError("label and field must share a source page")
                key=(src.material_id,src.page_index,tuple(src.bbox or ()))
                groups.setdefault(key,set()).add(field.name)
                cite(src,f"“{field.name}”所在标签的独立闭合边界。")
        if any(len(names)==2 for names in groups.values()):
            decisions.append(("pass","same_label","两个字段位于同一张边界可辨的标签中。"))
        elif len(groups)==2 and {f.name for f in page.fields}=={"型号","材料编号"} and disjoint(groups):
            decisions.append(("reject","separate_labels","两个字段分别位于两张独立标签中。"))
        elif page.complete and not groups and {f.name for f in page.fields}=={"型号","材料编号"}:
            cite(page.source,page.basis)
            decisions.append(("reject","no_label_boundary","完整可见的包装面上，两字段周围无独立标签边界。"))
        elif page.complete and groups and len({f.name for f in page.fields})==1:
            cite(page.source,page.basis)
            missing={"型号","材料编号"}-{f.name for f in page.fields}
            decisions.append(("reject","label_field_absent","完整检查范围中缺少字段："+ "、".join(sorted(missing))+"。"))
        else:
            cite(page.source,page.basis)
            decisions.append(("ambiguous","label_boundary_unconfirmed","字段位置、标签边界或检查范围尚未确认。"))
    if not decisions:
        decisions.append(("ambiguous","label_boundary_unconfirmed","缺少可定位标签的材料。"))
    label,code,reason=min(decisions,key=lambda d: ("pass","reject","ambiguous").index(d[0]))
    return dict(label=label,applicability="applicable",reason_code=code,reason=reason,evidence=evidence)


def readiness():
    task=dict(rule_id="R021",rule_version="3.0",materials=[dict(material_id="p",page_index=1)])
    ref=Source(material_id="p",page_index=1,bbox=[.1,.1,.9,.9])
    fields=[LabelField(name=n,source=ref,boundary=ref) for n in ("型号","材料编号")]
    if evaluate(task,[LabelPage(source=ref,fields=fields,complete=True,basis="probe")])["label"]!="pass":
        raise ValueError("R021 readiness failed")
