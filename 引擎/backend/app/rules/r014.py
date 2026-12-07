"""R014 v3.0, fixed-width batch numbers in the proleptic Gregorian calendar."""
from datetime import date
import re

from app.rules.b001_facts import Source, StrictModel
from app.rules.b001_normalization import normalize_text

QUOTE = "包装“批次号”须为真实公历日期 YYYYMMDD、一个半角连字符、3 位数字流水号。非法日期或字段结构错误判为 reject。"


class BatchField(StrictModel):
    source: Source
    value: str | None
    basis: str


def classify(value):
    if value is None:
        return "ambiguous", "batch_unconfirmed", "未取得完整清晰的包装批次号。"
    text = normalize_text(value)
    match = re.fullmatch(r"([0-9]{4})([0-9]{2})([0-9]{2})-[0-9]{3}", text)
    if not match:
        serial=re.fullmatch(r"[0-9]{8}-([0-9]*)", text)
        reason=(f"流水号有 {len(serial[1])} 位，要求恰好 3 位。" if serial else
                "要求依次为八位日期、一个半角连字符和三位数字流水号。")
        return "reject", "batch_structure", f"批次号 {value!r} 结构不符。{reason}"
    try:
        date(*map(int, match.groups()))
    except ValueError:
        return "reject", "batch_date_invalid", f"批次号 {value!r} 的日期不是有效公历日期。"
    return "pass", "batch_valid", f"批次号 {value!r} 的日期、半角连字符和三位流水号符合要求。"


def evaluate(task, facts):
    if (task["rule_id"],task["rule_version"]) != ("R014","3.0"):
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
    if classify("20000229-001")[0] != "pass" or classify("19000229-001")[1] != "batch_date_invalid":
        raise ValueError("R014 calendar probe failed")
