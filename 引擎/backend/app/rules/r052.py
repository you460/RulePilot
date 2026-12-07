from .b001_normalization import normalize_model,normalize_text
from .f09_spec import component_conflict,observe,result

QUOTE="证明文件每个型号对应一个规格。declared_model 对应规格须等于包装规格，不得借用同文件另一型号的规格。"


def evaluate(task,facts):
    packs,docs,ev=observe(task,facts,"R052",QUOTE,{"spec","mapping"})
    raw=task["metadata"].get("declared_model")
    target=normalize_model(raw) if isinstance(raw,str) else ""
    package={normalize_text(a.value) for p in packs if p.kind=="package" for a in p.entries if a.kind=="spec"}
    found=set()
    missing=False
    for pages in docs.values():
        table={}
        for p in pages:
            for row in p.entries:
                if p.kind=="certificate" and row.kind=="mapping":
                    table.setdefault(normalize_model(row.value),set()).add(normalize_text(row.other))
        if any(len(specs)>1 for specs in table.values()):
            return result("reject","multiple_specifications","同份证明内同一型号对应多个不同规格。",ev)
        found.update(table.get(target,set()))
        missing |= bool(target and table and target not in table and all(p.complete for p in pages))
    if not target:
        return result("ambiguous","model_unknown","申报型号未知，无法选定证明行。",ev)
    if component_conflict(task):
        return result("ambiguous","component_conflict","包装与证明被标注为不同部件，无法用于同一项比较。",ev)
    if not found and missing and len(docs)==1:
        return result("reject","declared_model_missing","完整证明表内没有申报型号对应行。",ev)
    if not package and packs and all(p.complete for p in packs):
        return result("reject","package_spec_missing","完整包装范围缺少规格字段。",ev)
    if len(package)!=1 or len(found)!=1:
        return result("ambiguous","spec_unconfirmed","包装规格或指定型号的证明规格不唯一或未读出。",ev)
    actual,expected=package.pop(),found.pop()
    same=actual==expected
    return result("pass" if same else "reject","spec_match" if same else "spec_mismatch",
                  f"包装规格 {actual!r}，申报型号 {raw!r} 的证明规格 {expected!r}。",ev)


def readiness():
    if evaluate(dict(rule_id="R052",rule_version="3.0",metadata={},materials=[]),[])["label"]!="ambiguous":
        raise ValueError("R052 readiness")
