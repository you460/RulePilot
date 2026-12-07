from fractions import Fraction
import re
from .f09_spec import component_conflict,observe,result

QUOTE="包装数字批次号须位于证明给出的数字闭区间内。批次号仅允许非负整数，前导零不影响本条数值比较。"


def evaluate(task,facts):
    packs,docs,ev=observe(task,facts,"R051",QUOTE,{"batch","invalid_batch","interval","lower","upper"})
    batches=set()
    for p in packs:
        for a in p.entries:
            if p.kind=="package" and a.kind=="invalid_batch":
                return result("reject","invalid_batch",a.value,ev)
            if p.kind!="package" or a.kind!="batch":
                continue
            if not re.fullmatch(r"[0-9]+",a.value):
                return result("reject","invalid_batch","清晰的包装批次号不是非负整数字串。",ev)
            batches.add(int(a.value))
    if component_conflict(task):
        return result("ambiguous","component_conflict","包装与证明被标注为不同部件，无法用于同一项比较。",ev)
    intervals=set()
    unclear=False
    for pages in docs.values():
        limits={"lower":set(),"upper":set()}
        for p in pages:
            if p.kind!="certificate":
                unclear=True
                continue
            for a in p.entries:
                if a.kind=="interval":
                    intervals.add((Fraction(a.value),Fraction(a.other)))
                if a.kind in limits:
                    limits[a.kind].add(Fraction(a.value))
        if any(limits.values()):
            if all(len(v)==1 for v in limits.values()):
                intervals.add((next(iter(limits["lower"])),next(iter(limits["upper"]))))
            else:
                unclear=True
    if not batches and packs and all(p.complete for p in packs):
        return result("reject","batch_missing","完整包装检查范围内缺少批次号。",ev)
    if len(batches)!=1 or len(intervals)!=1 or unclear:
        return result("ambiguous","batch_range_unknown","批次号或可归属于同份证明的唯一区间未确认。",ev)
    lo,hi=next(iter(intervals))
    if lo>hi:
        return result("ambiguous","unordered_range","证明区间下限大于上限。",ev)
    n=batches.pop()
    inside=lo<=n<=hi
    return result("pass" if inside else "reject","batch_in_range" if inside else "batch_outside",
                  f"包装批次号按整数为 {n}，证明闭区间为 [{lo}, {hi}]。",ev)


def readiness():
    if evaluate(dict(rule_id="R051",rule_version="3.0",metadata={},materials=[]),[])["label"]!="ambiguous":
        raise ValueError("R051 readiness")
