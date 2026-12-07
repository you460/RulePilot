from .f02_identity import context, model, package_values, result

QUOTE="型号含数字 0 或 1 时，包装与申报必须仍按字符身份匹配，不接受字母 O 或 I 替代。图像无法区分相似字符时判为 ambiguous。"


def evaluate(task,facts):
    bound,ev=context(task,facts,"R012",QUOTE)
    values,clear=package_values(bound)
    declared=model(task["metadata"].get("declared_model"))
    triggered=any("0" in x or "1" in x for x in values|{declared})
    if not triggered:
        if declared and len(values)==1 and clear:
            return result("pass","rule_not_applicable","包装及申报两个完整型号均不含数字 0 或 1。",ev,"not_applicable")
        return result("ambiguous","digit_condition_unknown","现有型号不足以确认是否含数字 0 或 1。",ev,"unknown")
    if not declared or not clear or len(values)!=1:
        return result("ambiguous","glyph_unconfirmed","申报值、包装字段或字形身份未核实。",ev)
    if values!={declared}:
        return result("reject","character_mismatch","按已核实字形与总则比较，包装型号与申报不一致。",ev)
    return result("pass","characters_match","数字及字母身份可核对，包装与申报型号匹配。",ev)


def readiness():
    if evaluate(dict(rule_id="R012",rule_version="3.0",metadata={"declared_model":"A0"},materials=[]),[])["applicability"]!="applicable":
        raise ValueError("R012 readiness")
