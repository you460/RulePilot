from .f10_condition import bind, complete, contents, result

QUOTE="declared_quantity 大于 1 时包装须有“内含物”清单；等于 1 时不适用（label=pass，applicability=not_applicable）。数量缺失或不是正整数时判为 ambiguous。"


def condition(metadata):
    qty=metadata.get("declared_quantity") if isinstance(metadata,dict) else None
    if type(qty) is not int or qty<1:
        return result("ambiguous","quantity_condition_unknown","申报数量缺失或不是正整数。",[],"unknown")
    if qty==1:
        return result("pass","rule_not_applicable","申报为单件。",[],"not_applicable")
    return None


def evaluate(task,facts):
    if (task["rule_id"],task["rule_version"])!=("R056","3.0"):
        raise ValueError("unsupported rule")
    early=condition(task["metadata"])
    if early:
        return early
    pages,ev=bind("R056",QUOTE,task,facts)
    if any(contents(panel) for p in pages if p.package for panel in p.panels):
        return result("pass","contents_list_present","已定位包装内含物标题及其清单项目。",ev)
    if complete(pages):
        return result("reject","contents_list_missing","完整包装范围缺少可用的内含物清单。",ev)
    return result("ambiguous","contents_list_unconfirmed","清单或包装范围无法完整核查。",ev)


def readiness():
    if condition({"declared_quantity":2}) is not None or condition({"declared_quantity":True})["applicability"]!="unknown":
        raise ValueError("R056 probe failed")
