"""R015 v3.0 whole-item count."""
import re

from app.rules.b001_facts import Source, StrictModel
from app.rules.b001_normalization import normalize_text

QUOTE = '“件数”字段须为不带小数点的正整数，后接“件”；0、负数、小数或仅写“一套”不满足要求。'


class CountField(StrictModel):
    source: Source
    value: str | None
    basis: str


def classify(value):
    if value is None: return "ambiguous","count_unconfirmed","件数值或其归属无法确认。"
    text=normalize_text(value)
    if re.fullmatch(r"[0-9]+件",text) and any(c in "123456789" for c in text):
        return "pass","count_valid",f"件数 {value!r} 为带单位的正整数。"
    return "reject","count_format",f"件数字段 {value!r} 不符合正整数后接件的要求。"


def evaluate(task, facts):
    if (task["rule_id"],task["rule_version"]) != ("R015","3.0"):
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
        decisions.append(classify(field.value))
    label,code,reason = min(decisions or [classify(None)],key=lambda d: ("reject","ambiguous","pass").index(d[0]))
    return dict(label=label,applicability="applicable",reason_code=code,reason=reason,evidence=evidence)


def readiness():
    if [classify(v)[0] for v in ("4件","0件","-4件","4.0件","4","",None)] != ["pass","reject","reject","reject","reject","reject","ambiguous"]:
        raise ValueError("count readiness")
