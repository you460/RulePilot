from .f02_identity import context, model, package_values, result

QUOTE="若包装使用 old_model，证明文件须明确写出 old_model 到 declared_model 的一对一替代关系。只同时列出两个型号而无替代关系不满足要求。"


def evaluate(task,facts):
    bound,ev=context(task,facts,"R011",QUOTE)
    values,clear=package_values(bound)
    old=model(task["metadata"].get("old_model"))
    new=model(task["metadata"].get("declared_model"))
    if not old or not clear or len(values)!=1:
        return result("ambiguous","old_model_use_unknown","包装是否使用任务指定旧型号未能确认。",ev,"unknown")
    if old not in values:
        return result("pass","rule_not_applicable","包装可核对的型号与指定旧型号不同。",ev,"not_applicable")
    if not new or new==old:
        return result("ambiguous","replacement_target_unknown","新型号缺失或新旧两端无法区别。",ev)
    proofs=[(p,m,i) for p,m,i in bound if m["role"]=="certificate_pages"]
    if not proofs:
        return result("reject","replacement_missing","使用旧型号但未提交证明文件。",ev)
    # Completeness is established only for an entirely inspected one-page
    # certificate. Multiple distinct certificates have no blanket precedence.
    if (len({i.get("document_id") or m["material_id"] for _,m,i in proofs})>1
            or len({p.sha256 for p,_,_ in proofs})>1
            or task["metadata"].get("expected_page_count",1)!=1
            or any(not p.complete for p,_,_ in proofs)):
        return result("ambiguous","replacement_unconfirmed","证明文件范围、映射方向或字段未读全。",ev)
    pairs={(model(a),model(b)) for p,_,_ in proofs for a,b in p.pairs}
    destinations={b for a,b in pairs if a==old}
    origins={a for a,b in pairs if b==new}
    if destinations=={new} and origins=={old}:
        return result("pass","replacement_confirmed","完整证明明确给出指定旧型号到申报型号的一对一替代。",ev)
    if not pairs:
        return result("reject","models_listed_only","完整文件为型号清单，没有定向替代声明。",ev)
    if len(destinations)>1 or len(origins)>1:
        return result("reject","replacement_not_unique","已明确列出的替代边不是一对一。",ev)
    if (new,old) in pairs:
        return result("reject","replacement_reversed","证明明确给出的替代方向与任务所需方向相反。",ev)
    return result("reject","replacement_not_proved","完整证明未给出所需方向的一对一替代关系。",ev)


def readiness():
    if evaluate(dict(rule_id="R011",rule_version="3.0",metadata={},materials=[]),[])["applicability"]!="unknown":
        raise ValueError("R011 readiness")
