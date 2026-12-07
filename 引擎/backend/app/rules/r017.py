"""R017 / 3.0. A date pair must belong to one visible label."""
from datetime import date
from typing import Literal
import re
from app.rules.b001_facts import Source, StrictModel

QUOTE = "标签同时给出“启用日”和“截止日”时，两者须为合法日期且启用日不晚于截止日。只给出一端不满足要求。"

class Endpoint(StrictModel):
    field: str
    source: Source
    state: Literal["read","absent","occluded","unknown","invalid_separator"]
    raw: str | None = None
    basis: str

class DateLabel(StrictModel):
    fields: list[Endpoint]

def evaluate(task, pages):
    if (task["rule_id"], task["rule_version"]) != ("R017","3.0"):
        raise ValueError("unsupported rule")
    evidence, decisions = [], []
    for material,page in zip(task["materials"],pages,strict=True):
        if material["role"] != "package_photos":
            continue
        dates, states = {}, []
        for f in page.fields:
            if (material["material_id"],material["page_index"]) != (f.source.material_id,f.source.page_index):
                raise ValueError("endpoint outside source")
            states.append(f.state)
            evidence.append(dict(f.source.model_dump(exclude_none=True),fact=f.field+"："+f.basis+(("，图上读数 "+f.raw) if f.raw else ""),rule_quote=QUOTE))
            if f.state=="invalid_separator":
                decisions.append(("reject","date_format_invalid","两个数字组之间可定位过长横划，与 YYYY-MM-DD 的短横格式不符。"))
            if f.state=="read":
                if not re.fullmatch(r"[0-9]{4}-[0-9]{2}-[0-9]{2}",f.raw or ""):
                    decisions.append(("reject","date_format_invalid","可核对的日期字段不符合总则 YYYY-MM-DD 格式。"))
                    continue
                try:
                    dates[f.field]=date.fromisoformat(f.raw)
                except ValueError:
                    decisions.append(("reject","date_invalid","读出的年月日不是合法公历日期。"))
        if "read" in states and "absent" in states:
            decisions.append(("reject","endpoint_missing","完整标签中只有一端给出日期。"))
        elif len(dates)==2:
            if dates["启用日"]>dates["截止日"]:
                decisions.append(("reject","interval_reversed","启用日晚于截止日。"))
            else:
                decisions.append(("pass","interval_ordered","两端均为合法公历日期，启用日不晚于截止日。"))
        elif "occluded" in states:
            decisions.append(("ambiguous","endpoint_occluded","遮挡覆盖日期值，区间无法确认。"))
        else:
            decisions.append(("ambiguous","endpoint_unconfirmed","字段、字形或完整标签的检查范围不足。"))
    label,code,reason=min(decisions,key=lambda r:["reject","ambiguous","pass"].index(r[0])) if decisions else ("ambiguous","endpoint_unconfirmed","没有可核对的标签。")
    return dict(label=label,applicability="applicable",reason_code=code,reason=reason,evidence=evidence)

def readiness():
    m=dict(material_id="probe",page_index=1,role="package_photos")
    fields=[Endpoint(field=k,source=Source(material_id="probe",page_index=1),state="read",raw="2028-02-29",basis="probe") for k in ("启用日","截止日")]
    task=dict(rule_id="R017",rule_version="3.0",materials=[m])
    if evaluate(task,[DateLabel(fields=fields)])["reason_code"]!="interval_ordered":
        raise ValueError("date readiness")
