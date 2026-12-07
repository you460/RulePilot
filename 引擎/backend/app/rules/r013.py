"""R013 v3.0 packaging material identifier."""
import re

from app.rules.b001_facts import Source, StrictModel
from app.rules.b001_normalization import normalize_text

QUOTE = '包装“材料编号”须为大写 QLAB- 后接恰好 6 位数字，前导零保留。字段清晰但格式不符判为 reject。'


class IdField(StrictModel):
    source: Source
    value: str | None
    basis: str
    invalid_structure: bool = False


def classify(value):
    if value is None: return "ambiguous","id_unconfirmed","材料编号原文或字段归属无法确认。"
    if re.fullmatch(r"QLAB-[0-9]{6}",normalize_text(value)):
        return "pass","id_valid",f"包装材料编号 {value!r} 符合指定格式。"
    return "reject","id_format",f"包装材料编号 {value!r} 不符合大写 QLAB- 后接六位数字的要求。"


def evaluate(task, facts):
    if (task["rule_id"],task["rule_version"]) != ("R013","3.0"):
        raise ValueError("unsupported rule")
    members = {(m["material_id"],m["page_index"]) for m in task["materials"]}
    evidence = []
    decisions = []
    for field in facts:
        if (field.source.material_id,field.source.page_index) not in members:
            raise ValueError("source outside task")
        fact = field.basis if field.value is None else f"{field.basis} 完整读数 {field.value!r}。"
        item = dict(field.source.model_dump(exclude_none=True),fact=fact,rule_quote=QUOTE)
        if item not in evidence:
            evidence.append(item)
        if field.invalid_structure:
            decisions.append(("reject","id_format","原图已确认编号存在与规定格式不符的字符或内部空格。"))
        else:
            decisions.append(classify(field.value))
    label,code,reason = min(decisions or [classify(None)],key=lambda d: ("reject","ambiguous","pass").index(d[0]))
    return dict(label=label,applicability="applicable",reason_code=code,reason=reason,evidence=evidence)


def readiness():
    if [classify(v)[0] for v in ("QLAB-000032","qlab-000032","QLAB.000032","QLAB-0032","QLAB-00 0032","",None)] != ["pass","reject","reject","reject","reject","reject","ambiguous"]:
        raise ValueError("id readiness")
