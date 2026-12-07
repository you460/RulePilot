"""R010 3.0 decisions from co-located, named packaging fields."""
from typing import Literal
from .b001_facts import Source, StrictModel
from .b001_normalization import normalize_model

QUOTE = "包装同时列出主型号和兼容型号时，declared_model 必须与“主型号”字段匹配。只出现在“兼容型号”列表中不满足要求。"


class Field(StrictModel):
    name: Literal["主型号","兼容型号"]
    source: Source
    values: list[str]
    status: Literal["value","unreadable","blank"]


class PackageFields(StrictModel):
    source: Source
    fields: list[Field]
    basis: str


def evaluate(task, pages):
    if (task["rule_id"],task["rule_version"]) != ("R010","3.0"):
        raise ValueError("unsupported rule")
    declared = task["metadata"].get("declared_model")
    expected = normalize_model(declared) if isinstance(declared,str) else ""
    evidence = []
    decisions = []
    members = {(m["material_id"],m["page_index"]) for m in task["materials"]}
    def cite(source, text):
        if (source.material_id,source.page_index) not in members:
            raise ValueError("source outside task")
        item = dict(source.model_dump(exclude_none=True), fact=text, rule_quote=QUOTE)
        if item not in evidence:
            evidence.append(item)

    for page in pages:
        fields = {f.name:f for f in page.fields}
        for f in page.fields:
            cite(f.source, f"{f.name}栏，{f.status}，可确认读数 {f.values!r}。")
        if not page.fields:
            cite(page.source,page.basis)
        if set(fields) != {"主型号","兼容型号"}:
            decisions.append(("ambiguous","field_scope_unconfirmed","未能确认同一包装同时列出的两个目标栏位。"))
            continue
        main, compat = fields["主型号"],fields["兼容型号"]
        if main.status == "blank":
            decisions.append(("reject","main_model_blank","完整主型号栏的值区明确为空。"))
        elif main.status != "value" or not expected:
            reason=("主型号无法读清，兼容型号不能替代主型号。" if main.status!="value"
                    else "申报型号缺失，无法与包装主型号比较。")
            decisions.append(("ambiguous","main_comparison_unknown",reason))
        elif normalize_model(main.values[0]) == expected:
            decisions.append(("pass","main_model_match",f"主型号 {main.values[0]!r} 与申报 {declared!r} 规范化后相同。"))
        elif expected in {normalize_model(v) for v in compat.values}:
            decisions.append(("reject","compatible_only_match",f"申报 {declared!r} 仅匹配兼容项，主型号为 {main.values[0]!r}。"))
        else:
            decisions.append(("reject","main_model_mismatch",f"主型号 {main.values[0]!r} 与申报 {declared!r} 不匹配。"))
    if not decisions:
        decisions.append(("ambiguous","field_scope_unconfirmed","缺少可确认两个目标栏位的包装观察。"))
    label,code,reason = min(decisions,key=lambda d: ("reject","ambiguous","pass").index(d[0]))
    return dict(label=label,applicability="applicable",reason_code=code,reason=reason,evidence=evidence)


def readiness():
    src=Source(material_id="probe",page_index=1)
    fields=[Field(name=n,source=src,values=[v],status="value") for n,v in [("主型号","A0"),("兼容型号","AO")]]
    page=PackageFields(source=src,fields=fields,basis="probe")
    for declared,label in [("a-0","pass"),("AO","reject")]:
        task=dict(rule_id="R010",rule_version="3.0",metadata={"declared_model":declared},materials=[src.model_dump()])
        if evaluate(task,[page])["label"] != label:
            raise ValueError("R010 executor readiness failed")
