from collections import defaultdict
import re
from .f02_identity import IdentityPage, context, result
from .b001_normalization import normalize_text

QUOTE="申报独立销售的多件商品，每件须有可读序列号且各序列号互不相同。缺号或重复判为 reject；因图像质量无法确认时判为 ambiguous。"


class SerialPage(IdentityPage):
    pixels_sha256: str


def item_id(value):
    if not isinstance(value,str):
        return None
    text=normalize_text(value).strip()
    match=re.fullmatch(r"(?:商品|产品|实物|单品|物件|ITEM|PRODUCT)(?:编号|第|[:#-])?([甲乙丙丁戊己庚辛壬癸一二三四五六七八九十]+|[A-Za-z0-9-]+)号?",text,re.I)
    return match[1] if match else text or None


def condition(metadata):
    scene=metadata.get("scenario") or {}
    sale=scene.get("independent_sale")
    qty=metadata.get("declared_quantity")
    if sale is False or (type(qty) is int and qty==1):
        return result("pass","rule_not_applicable","任务已明确为非独立销售或单件商品。",[],"not_applicable")
    if sale is not True or type(qty) is not int or qty<2:
        return result("ambiguous","sale_condition_unknown","独立销售声明或多件数量未确认。",[],"unknown")


def evaluate(task,facts):
    if (task["rule_id"],task["rule_version"])!=("R009","3.0"):
        raise ValueError("unsupported rule")
    outcome=condition(task["metadata"])
    if outcome:
        return outcome
    bound,ev=context(task,facts,"R009",QUOTE)
    ids=defaultdict(set)
    blank=set()
    materials=defaultdict(set)
    for p,m,info in bound:
        if m["role"]=="product_photos" or p.kind=="numbered_product":
            owner=item_id(info.get("component_id")) or item_id(p.item)
            for digest in (p.sha256,getattr(p,"pixels_sha256",None)):
                if digest and owner:
                    materials[digest].add(owner)
    conflicts={h for h,keys in materials.items() if len(keys)>1}
    unknown=False
    for p,m,info in bound:
        if m["role"]!="product_photos" and p.kind!="numbered_product":
            continue
        declared=item_id(info.get("component_id"))
        printed=item_id(p.item)
        item=declared or printed
        unidentified=(p.kind=="unkeyed_product" and m["role"]=="product_photos" and not printed and declared)
        if (p.sha256 in conflicts or getattr(p,"pixels_sha256",None) in conflicts
                or info.get("source_type")!="photo" or not item
                or not (unidentified or (p.kind in ("product","numbered_product") and printed==item))):
            unknown=True
            continue
        ids[item]
        if unidentified:
            ref=p.regions[0] if p.regions else p.source
            ev.append(dict(ref.model_dump(exclude_none=True),rule_quote=QUOTE,
                           fact=f"实拍页内可定位商品本体，任务在该材料的 component_id 中申报其为 {declared}。"))
        if p.complete and p.value:
            ids[item].add(normalize_text(p.value))
        elif p.complete and p.blank:
            blank.add(item)
    if blank-set(k for k,v in ids.items() if v):
        return result("reject","serial_missing","已绑定实物的完整序列号栏明确为空。",ev)
    verified=[next(iter(v)) for k,v in ids.items() if len(v)==1 and k not in blank]
    if len(set(verified))<len(verified):
        return result("reject","serial_repeated","在两个不同且可定位的实物编号下读到相同序列号。",ev)
    if conflicts:
        return result("ambiguous","item_binding_conflict","同一源图被绑定到不同商品，无法确认独立件数。",ev)
    if unknown or blank or len(verified)!=len(ids) or len(ids)!=task["metadata"]["declared_quantity"]:
        return result("ambiguous","serial_unconfirmed","实物数量、绑定或至少一个序列号未获唯一核实。",ev)
    return result("pass","serials_unique","逐件绑定的可读序列号覆盖申报数量且互不相同。",ev)


def readiness():
    if condition({"scenario":{"independent_sale":False}})["label"]!="pass":
        raise ValueError("R009 readiness")
