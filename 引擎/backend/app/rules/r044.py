from .f08_status import observations,result
from .r048 import date_value

QUOTE="证明文件有效起始日与截止日须合法且有序，审核基准日期须位于闭区间内。到期日当天仍满足本条。"
START,END="有效起始日","有效截止日"


def evaluate(task,facts):
    docs,ev=observations(task,facts,"R044",QUOTE)
    review=date_value(task["review_date"])
    unknown=not docs or not review
    for pages in docs.values():
        values={START:set(),END:set()}
        for page in pages:
            if not page.identified:
                unknown=True
                continue
            for field in page.dates:
                value=date_value(field.value)
                if field.value is not None and value is None:
                    return result("reject","invalid_validity_date",field.name+"不是格式正确的合法公历日期。",ev)
                values[field.name].add(value)
        if any(len(v)>1 for v in values.values()):
            unknown=True
            continue
        start=next(iter(values[START]),None)
        end=next(iter(values[END]),None)
        if start and end and start>end:
            return result("reject","reversed_validity","有效起始日晚于有效截止日。",ev)
        if review and ((start and review<start) or (end and review>end)):
            return result("reject","outside_validity",f"审核日 {review} 在可确认的有效期界限之外。",ev)
        if not start or not end:
            if all(p.identified and p.complete for p in pages) and not all(values.values()) and len(docs)==1:
                return result("reject","validity_date_missing","完整可读的证明范围缺少必要日期字段。",ev)
            unknown=True
    if unknown:
        return result("ambiguous","validity_unconfirmed","日期、文件归属或检查范围尚未确认。",ev)
    return result("pass","validity_inclusive",f"审核日 {review} 位于已核实的闭区间内。",ev)


def readiness():
    if evaluate(dict(rule_id="R044",rule_version="3.0",metadata={},materials=[],review_date="2026-12-05"),[])["label"]!="ambiguous":
        raise ValueError("R044 readiness")
