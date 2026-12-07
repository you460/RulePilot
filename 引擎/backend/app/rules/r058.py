from datetime import date
from .b001_normalization import parse_date
from .f10_condition import bind, result

QUOTE="生产日期早于 2026-01-01 时型号前缀要求 OLD-，当天及之后要求 NEW-。前缀大小写精确比较，不按审核日期选版本。"
BOUNDARY=date(2026,1,1)


def production_date(metadata):
    raw=metadata.get("production_date") if isinstance(metadata,dict) else None
    try:
        return parse_date(raw) if isinstance(raw,str) else None
    except ValueError:
        return None


def evaluate(task,facts):
    if (task["rule_id"],task["rule_version"])!=("R058","3.0"):
        raise ValueError("unsupported rule")
    pages,ev=bind("R058",QUOTE,task,facts)
    produced=production_date(task["metadata"])
    if produced is None:
        return result("ambiguous","production_date_unconfirmed","缺少有效的任务生产日期。",ev)
    expected="OLD-" if produced<BOUNDARY else "NEW-"
    values=[p.text for page in pages for p in page.prefixes if p.text is not None]
    reason=f"生产日为 {produced.isoformat()}，要求型号以 {expected} 开头。"
    if any(not text.startswith(expected) for text in values):
        return result("reject","model_prefix_mismatch",reason+"可见型号不符合此前缀。",ev)
    if values and all(p.text is not None for page in pages for p in page.prefixes):
        return result("pass","model_prefix_matches",reason+"已确认对应的印刷前缀。",ev)
    if pages and all(p.package and p.complete and not p.prefixes for p in pages):
        return result("reject","model_missing",reason+"完整包装面未见型号。",ev)
    return result("ambiguous","model_prefix_unconfirmed",reason+"可见型号或前缀未确认。",ev)


def readiness():
    if production_date({"production_date":"2026-01-01"})!=BOUNDARY or production_date({}) is not None:
        raise ValueError("R058 probe failed")
