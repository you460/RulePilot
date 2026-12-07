from fractions import Fraction
from .f07_parts import cited,result

QUOTE="包装声明的三类练习填充物百分比须均在 0 至 100 之间，且合计恰好为 100%。不允许把缺失值当作零。"


def evaluate(task,facts):
    pages,ev=cited(task,facts,"R040",QUOTE)
    good=missing=False
    for p in pages:
        values=[Fraction(a.percent) for a in p.parts if a.percent is not None]
        if any(v<0 or v>100 for v in values):
            return result("reject","percentage_range","可见填充物百分比超出闭区间 [0,100]。",ev)
        distinct=len({a.name for a in p.parts})==len(p.parts)
        if distinct and len(values)<3 and len(p.parts)<=3 and sum(values)>100:
            return result("reject","partial_total_exceeds_limit","已确认的不同类别合计超过100%，其余项取合法值也无法满足总和。",ev)
        if distinct and len(p.parts)==len(values)==3:
            if sum(values)!=100:
                return result("reject","percentage_total","三类填充物的精确百分比之和不等于 100%。",ev)
            good=True
        elif p.complete:
            missing=True
    if good:
        return result("pass","percentages_match","三类填充物各自在范围内且合计恰好 100%。",ev)
    if missing and len(pages)==1:
        return result("reject","incomplete_declaration","完整的填充物声明未列全三类及各自的百分比。",ev)
    return result("ambiguous","percentages_unknown","无法确认三类身份或完整百分比。",ev)


def readiness():
    if evaluate(dict(rule_id="R040",rule_version="3.0",materials=[]),[])["label"]!="ambiguous":
        raise ValueError("R040 readiness")
