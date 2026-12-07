"""Compare the two assigned packaging faces using exact rational grams."""
from decimal import Decimal, localcontext
from fractions import Fraction
from typing import Literal

from app.rules.b001_facts import Source, StrictModel

QUOTE = "包装正面与背面标称重量换算为 g 后，相差不得超过较大值的 1%。两个值均须大于零，恰好 1% 允许。"
FACTORS = {"g": 1, "kg": 1000}


def decimal_grams(value):
    # All values originate from finite decimal literals, scaling by 1000 or /100.
    with localcontext() as ctx:
        ctx.prec=len(str(abs(value.numerator)))+4*len(str(value.denominator))+2
        return format(Decimal(value.numerator)/Decimal(value.denominator),"f")


class WeightPage(StrictModel):
    source: Source
    field: Source | None = None
    caption_face: Literal["front", "back"] | None = None
    number: str | None = None
    unit: str | None = None
    absent: bool = False
    basis: str


def evaluate(task, facts):
    if (task["rule_id"], task["rule_version"]) != ("R041","3.0"):
        raise ValueError("unsupported rule")
    members={(m["material_id"],m["page_index"]) for m in task["materials"] if m["role"]=="package_photos"}
    contexts=task["metadata"].get("material_context",{})
    values={"front":set(),"back":set()}
    components=set()
    absent=set()
    uncertain=set()
    cited=[]
    names={"front":"正面","back":"背面"}
    for page in facts:
        src=page.source
        key=(src.material_id,src.page_index)
        if key not in members:
            continue
        ctx=contexts.get(src.material_id,{})
        face=ctx.get("face_id")
        if face in {"left","right","top","bottom"} and not page.caption_face:
            continue
        if face in names and ctx.get("component_id"):
            components.add(ctx["component_id"])
        field=page.field or src
        if (field.material_id,field.page_index)!=key:
            raise ValueError("field outside source page")
        description=page.basis
        if face not in names or (page.caption_face and page.caption_face!=face):
            description+=" 面身份未确认或与可见标题冲突。"
            uncertain.add(face if face in names else "unknown")
        elif page.number is not None and page.unit in FACTORS:
            grams=Fraction(page.number)*FACTORS[page.unit]
            values[face].add(grams)
            description+=f" {names[face]}标称重量 {page.number} {page.unit}，换算为 {decimal_grams(grams)} g。"
        elif page.absent:
            absent.add(face)
        else:
            uncertain.add(face)
        cited.append(dict(field.model_dump(exclude_none=True),fact=description,rule_quote=QUOTE))
    def result(label,code,reason):
        return dict(label=label,applicability="applicable",reason_code=code,reason=reason,evidence=cited)
    if any(v<=0 for group in values.values() for v in group):
        return result("reject","nonpositive_weight","已确认的标称重量不大于零。")
    if any(not values[f] and f in absent and f not in uncertain and "unknown" not in uncertain for f in names):
        return result("reject","weight_field_absent","完整可读的指定包装面缺少标称重量字段。")
    if any(len(values[f])!=1 for f in names) or uncertain or absent or len(components)>1:
        return result("ambiguous","weight_pair_unconfirmed","未能唯一确认正面和背面的标称重量及单位。")
    front,back=(next(iter(values[f])) for f in names)
    delta=abs(front-back)
    larger=max(front,back)
    ok=100*delta<=larger
    reason=f"正面 {decimal_grams(front)} g，背面 {decimal_grams(back)} g；差值 {decimal_grams(delta)} g，允许上限 {decimal_grams(larger/100)} g（较大值的 1%）。"
    return result("pass" if ok else "reject","within_weight_tolerance" if ok else "weight_difference_exceeded",reason)


def readiness():
    pages=[WeightPage(source=Source(material_id=f,page_index=1),number=n,unit="g",basis="probe")
           for f,n in (("front","99"),("back","100"))]
    task=dict(rule_id="R041",rule_version="3.0",metadata={"material_context":{f:{"face_id":f} for f in ("front","back")}},
              materials=[dict(**p.source.model_dump(exclude_none=True),role="package_photos") for p in pages])
    if evaluate(task,pages)["label"]!="pass":
        raise ValueError("R041 readiness failed")
