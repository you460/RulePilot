"""Package quantities and exact unit comparisons for the three F07 rules."""
from fractions import Fraction
import re
import unicodedata

from app.rules.b001_facts import StrictModel, Source
from app.rules.r035 import Reading


class UnitsPage(StrictModel):
    source: Source
    package: bool
    complete: bool
    readings: list[Reading]
    basis: str


KEYS = {"容量":"capacity","包装容量":"capacity","标称容量":"capacity","Capacity":"capacity",
        "净重":"net","净重量":"net","Net weight":"net","总重":"gross","总重量":"gross","Gross weight":"gross",
        "可调高度":"height","可调高度范围":"height","可调高度区间":"height","可调高度范围(cm)":"height_cm",
        "Adjustable height":"height"}
FIELD = re.compile(r"^("+"|".join(re.escape(k) for k in sorted(KEYS,key=len,reverse=True))+r")\s*[:：]?\s*(.*)$")
NUM = r"[+-]?(?:[0-9]+(?:\.[0-9]+)?|\.[0-9]+)"
UNIT = r"[A-Za-z\u4e00-\u9fff]+"
SINGLE = re.compile(rf"({NUM})\s*({UNIT})")
INTERVAL = re.compile(rf"({NUM})\s*([A-Za-z]*)\s*(?:[-–—~～至到])\s*({NUM})\s*({UNIT})")
FACTORS = {"capacity":{"L":1000,"mL":1},"net":{"g":1,"kg":1000},"gross":{"g":1,"kg":1000},
           "height":{"cm":1,"mm":Fraction(1,10)}}
FIELDS = {"R037":{"capacity"},"R038":{"net","gross"},"R039":{"height"}}


def base_values(field, readings):
    """Convert one quantity or interval to its base unit using exact arithmetic."""
    factors = FACTORS[field]
    if any(unit not in factors for _, unit in readings):
        return None
    return tuple(Fraction(value) * factors[unit] for value, unit in readings)


def declaration(meta,key):
    n=meta.get(key) if isinstance(meta,dict) else None
    if type(n) in (float,int):
        try:
            return Fraction(str(n))
        except ValueError:
            pass
    return None


def evaluate_units(rule,quote,task,facts):
    if (task["rule_id"],task["rule_version"]) != (rule,"3.0"):
        raise ValueError("unsupported rule")
    target=declaration(task["metadata"],"declared_capacity_ml" if rule=="R037" else "declared_height_cm")
    evidence=[]
    violations=[]
    satisfied=False
    unresolved=False
    seen=set()
    seen_values={}
    complete=True
    packages=0
    for mat,page in zip(task["materials"],facts,strict=True):
        if mat["role"]!="package_photos":
            continue
        def cite(src,text):
            if (src.material_id,src.page_index)!=(mat["material_id"],mat["page_index"]):
                raise ValueError("quantity outside source page")
            item=dict(src.model_dump(exclude_none=True),fact=text,rule_quote=quote)
            if item not in evidence:
                evidence.append(item)
        cite(page.source,page.basis)
        complete &= page.complete and page.package
        if not page.package:
            continue
        packages+=1
        values={}
        for reading in page.readings:
            text=unicodedata.normalize("NFKC",reading.text).strip()
            match=FIELD.fullmatch(text)
            if not match:
                continue
            key=KEYS[match[1]]
            value=match[2]
            if key=="height_cm":
                key="height"
                value+=" cm" if not re.search("[A-Za-z]$",value) else ""
            if key not in FIELDS[rule]:
                continue
            cite(reading.source,"包装字段复读："+text)
            seen.add(key)
            parsed=(INTERVAL if key=="height" else SINGLE).fullmatch(value)
            if not parsed:
                unresolved=True
                continue
            if key=="height":
                lo,u1,hi,u2=parsed.groups()
                raw=[(lo,u1 or u2),(hi,u2)]
            else:
                raw=[parsed.groups()]
            nums=base_values(key,raw)
            if nums is None:
                violations.append(("unsupported_unit","规定字段出现不允许的单位。"))
                continue
            values.setdefault(key,set()).add(nums)
            seen_values.setdefault(key,set()).add(nums)
            if key in ("net","gross") and nums[0]<=0:
                violations.append(("nonpositive_weight","净重或总重不大于零。"))
            elif key=="height" and nums[0]>nums[1]:
                violations.append(("inverted_range","可调高度下端点大于上端点。"))
        if any(len(v)>1 for v in values.values()):
            unresolved=True
            continue
        if rule=="R038" and values.keys()>={"net","gross"}:
            net=next(iter(values["net"]))[0]
            gross=next(iter(values["gross"]))[0]
            if net>gross:
                violations.append(("net_exceeds_gross",f"同页净重 {net} g 大于总重 {gross} g。"))
            else:
                satisfied=True
    def result(label,code,reason):
        return dict(label=label,applicability="applicable",reason_code=code,reason=reason,evidence=evidence)
    if violations:
        return result("reject",*violations[0])
    if packages and complete and FIELDS[rule]-seen:
        return result("reject","quantity_field_missing","完整包装检查范围缺少规定字段。")
    if unresolved or any(len(v)>1 for v in seen_values.values()):
        return result("ambiguous","quantity_unconfirmed","字段读数、单位或实体不唯一。")
    if rule=="R038" and satisfied:
        return result("pass","weight_order","同一包装给出的两项重量均为正，净重不大于总重。")
    if rule!="R038" and target is not None:
        key=next(iter(FIELDS[rule]))
        if key in seen_values:
            values=next(iter(seen_values[key]))
            if rule=="R037":
                ok=values[0]==target
                reason=f"包装容量换算为 {values[0]} mL，申报值为 {target} mL。"
            else:
                ok=values[0]<=target<=values[1]
                reason=f"包装区间为 [{values[0]}, {values[1]}] cm，申报值为 {target} cm。"
            return result("pass" if ok else "reject","quantity_matches" if ok else "quantity_mismatch",reason)
    return result("ambiguous","quantity_unconfirmed","缺少可信申报值、完整包装范围或可绑定的数值读数。")
