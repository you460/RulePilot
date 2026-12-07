from datetime import date
import re
from .b001_normalization import normalize_text
from .f07_parts import cited,result

QUOTE="声明“生产后 30 天内用于练习”的样品，审核基准日期须不早于生产日且不晚于生产日加 30 个自然日。无需判断现实保质安全性。"
CLAIMS={"生产后 30 天内用于练习","生产后30天内用于练习"}


def iso(s):
    if not isinstance(s,str) or not re.fullmatch(r"[0-9]{4}-[0-9]{2}-[0-9]{2}",s):
        return None
    try:
        return date.fromisoformat(s)
    except ValueError:
        return None


def evaluate(task,facts):
    pages,ev=cited(task,facts,"R042",QUOTE)
    meta=task["metadata"]
    raw=meta.get("declared_use")
    use=normalize_text(raw) if isinstance(raw,str) else ""
    claimed=any(p.claim for p in pages)
    if use and use not in CLAIMS and use not in {"unknown","未知"}:
        if claimed:
            return result("ambiguous","use_conflict","用途申报与包装说明冲突。",ev,"unknown")
        return result("pass","rule_not_applicable","用途声明不属于生产后30天内用于练习。",[],"not_applicable")
    if use not in CLAIMS and not claimed:
        return result("ambiguous","use_unknown","缺少明确的三十天练习用途声明。",ev,"unknown")
    dates={p.production for p in pages if p.date_ref}
    if meta.get("production_date") is not None:
        declared=meta["production_date"]
        dates.add(declared if isinstance(declared,str) else None)
    start=iso(next(iter(dates))) if len(dates)==1 else None
    review=iso(task["review_date"])
    if not start or not review:
        return result("ambiguous","production_unconfirmed","生产日期未知、非法或多个来源冲突。",ev)
    days=(review-start).days
    reason=f"生产日 {start}，审核日 {review}，相隔 {days} 个自然日。"
    return result("pass","inside_window",reason,ev) if 0<=days<=30 else result("reject","outside_window",reason,ev)


def readiness():
    task=dict(rule_id="R042",rule_version="3.0",materials=[],metadata=dict(declared_use="生产后30天内用于练习",production_date="2024-02-01"))
    for day,expected in (("2024-03-02","pass"),("2024-03-03","reject")):
        if evaluate(dict(task,review_date=day),[])["label"]!=expected:
            raise ValueError("R042 readiness")
