from .b001_normalization import normalize_text
from .f06_warn import wrapped
from .f10_condition import ConditionPage, bind, complete, result
from .r035 import Reading

PHRASE="充电前阅读说明"


class CheckedChargingPage(ConditionPage):
    confirmed: bool
    checks: list[Reading]

QUOTE="仅当 category 为“桌面灯”且 power_mode 为“可充电”时，包装须包含“充电前阅读说明”。其他明确类别或供电方式不适用（label=pass，applicability=not_applicable）。"


def condition(metadata):
    values=[]
    for key,expected in (("category","桌面灯"),("power_mode","可充电")):
        raw=metadata.get(key) if isinstance(metadata,dict) else None
        text=normalize_text(raw) if isinstance(raw,str) else ""
        if text and text not in {"unknown","未知","不详"} and text!=expected:
            return result("pass","rule_not_applicable","已知类别或供电方式排除了触发条件。",[],"not_applicable")
        values.append(text==expected)
    if not all(values):
        return result("ambiguous","charging_condition_unknown","类别或供电方式未确认。",[],"unknown")
    return None


def evaluate(task,facts):
    if (task["rule_id"],task["rule_version"])!=("R055","3.0"):
        raise ValueError("unsupported rule")
    early=condition(task["metadata"])
    if early:
        return early
    pages,ev=bind("R055",QUOTE,task,facts)
    disputed=False
    confirmed=False
    for page in pages:
        if not page.package or not any(PHRASE in text for panel in page.panels for text in wrapped(panel)):
            continue
        if isinstance(page,CheckedChargingPage):
            for check in page.checks:
                if (check.source.material_id,check.source.page_index)!=(page.source.material_id,page.source.page_index):
                    raise ValueError("charging check outside source page")
                ev.append(dict(check.source.model_dump(exclude_none=True),rule_quote=QUOTE,fact=check.text))
            confirmed |= page.confirmed
            disputed |= not page.confirmed
        else:
            confirmed=True
    if confirmed:
        return result("pass","charging_warning_present","触发条件成立，包装上可定位规定警示。",ev)
    if disputed:
        return result("ambiguous","charging_warning_readers_disagree","模型读出了规定文字，同一位置的独立复读未能逐字确认。",ev)
    if complete(pages):
        return result("reject","charging_warning_missing","完整包装范围内缺少规定警示。",ev)
    return result("ambiguous","charging_warning_unconfirmed","包装警示或检查范围未确认。",ev)


def readiness():
    if condition({"category":"桌面灯","power_mode":"可充电"}) is not None or condition({})["applicability"]!="unknown":
        raise ValueError("R055 probe failed")
