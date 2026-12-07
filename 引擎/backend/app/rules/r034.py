from .f06_steps import inspect_facts,result

QUOTE="申报可在收纳状态拆卸的商品，说明须同时给出“使用时不可拆卸”和“收纳时可拆卸”。缺失任一条件或将两条件互换不符合。"
REQUIRED={"使用时不可拆卸","收纳时可拆卸"}


def condition(metadata):
    scenario=metadata.get("scenario") if isinstance(metadata,dict) else None
    flag=scenario.get("can_disassemble_in_storage") if isinstance(scenario,dict) else None
    if flag is False:
        return result("pass","rule_not_applicable","申报收纳状态不可拆卸。",[],"not_applicable")
    if flag is not True:
        return result("ambiguous","storage_condition_unknown","收纳拆卸申报未知。",[],"unknown")
    return None


def evaluate(task,facts):
    if (task["rule_id"],task["rule_version"])!=("R034","3.0"):
        raise ValueError("unsupported rule")
    outcome=condition(task["metadata"])
    if outcome is not None:
        return outcome
    evidence,sections=inspect_facts(task,facts,"R034",QUOTE)
    contexts=task["metadata"].get("material_context")
    groups={}
    complete=False
    for material,page in sections:
        ctx=contexts.get(material["material_id"]) if isinstance(contexts,dict) else None
        doc=ctx.get("document_id") if isinstance(ctx,dict) else None
        key=("document",doc) if isinstance(doc,str) and doc.strip() else ("material",material["material_id"])
        texts={r.text.rstrip("。") for r in page.lines}
        if texts & {"使用时可拆卸","收纳时不可拆卸"}:
            return result("reject","conditions_reversed","可见说明把拆卸权限用于错误场景。",evidence)
        groups.setdefault(key,set()).update(texts)
        complete |= page.complete
    if any(REQUIRED<=texts for texts in groups.values()):
        return result("pass","both_conditions","同一说明中可见使用和收纳两项条件。",evidence)
    if complete and len(sections)==1 and len(task["materials"])==1:
        return result("reject","condition_missing","完整说明缺少使用或收纳条件。",evidence)
    return result("ambiguous","conditions_unconfirmed","说明范围、条件文字或同一文件归属不足。",evidence)


def readiness():
    if condition({"scenario":{"can_disassemble_in_storage":False}})["applicability"]!="not_applicable":
        raise ValueError("R034 readiness")
