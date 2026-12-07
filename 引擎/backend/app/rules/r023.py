"""Intersect task-declared finite cut segments with fields on a common label."""
from fractions import Fraction

from .f04_geometry import check, cite, finish

QUOTE = "标签同时承载型号和材料编号时，两字段都不得被任务标明的开封切线穿过。切线只穿过空白边缘可接受。"


def segment(entry):
    if not isinstance(entry, dict):
        return None
    points = entry.get("points", entry.get("endpoints"))
    if points is None:
        for a, b in (("start","end"), ("p1","p2")):
            if a in entry and b in entry:
                points = [entry[a],entry[b]]
                break
    if not isinstance(points,list) or len(points)!=2 or points[0]==points[1]:
        return None
    if not all(isinstance(p,list) and len(p)==2 and
               all(type(x) in (int,float) and 0<=x<=1 for x in p) for p in points):
        return None
    return points


def crosses(points, box):
    # Clip the parameter interval to the open interior on each axis.
    start, end = points
    lo, hi = Fraction(0), Fraction(1)
    for axis in (0,1):
        a,b,left,right = (Fraction(str(v)) for v in (start[axis],end[axis],box[axis],box[axis+2]))
        if a == b:
            if not left < a < right:
                return False
            continue
        first,last = sorted(((left-a)/(b-a),(right-a)/(b-a)))
        lo,hi = max(lo,first), min(hi,last)
    return lo < hi


def evaluate(task, facts):
    check(task, "R023")
    cuts = task["metadata"].get("opening_cut_lines")
    evidence = []
    hit = verified = False
    ids = {m["material_id"] for m in task["materials"]}
    unknown = not isinstance(cuts,list) or not cuts
    if isinstance(cuts,list):
        unknown |= any(not isinstance(c,dict) or not isinstance(c.get("material_id"),str) or
                       c["material_id"] not in ids or not segment(c) for c in cuts)
    for page, material in zip(facts, task["materials"], strict=True):
        if material["role"] not in {"package_photos","product_photos","tag_photos"}:
            continue
        groups = {}
        for field in page.fields:
            if field.boundary:
                groups.setdefault(tuple(field.boundary.bbox), []).append(field)
        pertinent = [fields for fields in groups.values() if len({f.name for f in fields})==2]
        lines = [segment(c) for c in cuts if isinstance(c,dict) and c.get("material_id")==page.source.material_id] if isinstance(cuts,list) else []
        if not lines:
            cite(evidence,page.source,"此页未提供可绑定的开封切线。",QUOTE)
            # Other views do not substitute for the page marked by the task.
            continue
        unknown |= not page.complete
        if not pertinent:
            cite(evidence,page.source,page.basis,QUOTE)
            verified |= page.complete
        for fields in pertinent:
            cite(evidence,fields[0].boundary,"型号和材料编号所在的同一标签。",QUOTE)
            for field in fields:
                for line in filter(None,lines):
                    crossing = crosses(line,field.source.bbox)
                    relation = "穿过" if crossing else "未穿过"
                    cite(evidence,field.source,f"任务切线 {line} {relation}{field.name}字段区域。",QUOTE)
                    hit |= crossing
                    verified = True
    if hit:
        decision = ("reject","cut_crosses_field","同一标签上的审核字段被指定开封切线穿过。")
    elif verified and not unknown:
        decision = ("pass","fields_clear","指定切线未穿过同一标签上受约束的字段。")
    else:
        decision = ("ambiguous","cut_unconfirmed","标签、字段或同页切线缺少可靠证据。")
    return finish(decision,evidence)


def readiness():
    assert crosses([[0,0],[1,1]],[.2,.2,.8,.8])
    assert not crosses([[0,.2],[1,.2]],[.2,.2,.8,.8])
