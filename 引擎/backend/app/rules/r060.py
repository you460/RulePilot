"""Keep the undefined small-box exception separate from observed model placement."""
from typing import Literal
from app.rules.b001_facts import Source, StrictModel

QUOTE="较小的练习盒可以把型号放在附签上，其他练习盒须把型号放在外包装。本规则及任务附件未定义“较小”的尺寸范围或判别方法。"
ROLES={"package_photos","tag_photos","product_photos"}


class Placement(StrictModel):
    source: Source
    carrier: Literal["package","tag","unknown"]
    status: Literal["present","absent","unconfirmed"]
    field: Source | None = None
    value: str | None = None
    regions: list[Source]
    basis: str
    face_number: int | None = None
    face_total: int | None = None
    complete_front_field: bool = False


def evaluate(task,facts):
    if (task["rule_id"],task["rule_version"])!=("R060","3.0"):
        raise ValueError("unsupported rule")
    meta=task["metadata"]
    scenario=meta.get("scenario")
    practice=scenario.get("is_practice_box") if isinstance(scenario,dict) else None
    members={(m["material_id"],m["page_index"]) for m in task["materials"] if m["role"] in ROLES}
    seen=set()
    checked={"package":set(),"tag":set(),"unknown":set()}
    coverage={"package":[],"tag":[]}
    evidence=[]
    for fact in facts:
        key=(fact.source.material_id,fact.source.page_index)
        if key not in members:
            continue
        seen.add(key)
        checked[fact.carrier].add(fact.status)
        if fact.carrier in coverage and fact.status=="absent":
            coverage[fact.carrier].append((fact.face_number,fact.face_total))
        def cite(ref,text):
            if (ref.material_id,ref.page_index)!=key:
                raise ValueError("placement outside source page")
            item=dict(ref.model_dump(exclude_none=True),fact=text,rule_quote=QUOTE)
            if item not in evidence:
                evidence.append(item)
        cite(fact.source,fact.basis)
        if fact.field:
            cite(fact.field,"型号字段读数："+fact.value if fact.value else "已检查的字段或遮挡区域。")
        for region in fact.regions:
            cite(region,"核验载体位置所用的可见区域。")
    def result(label,code,reason,app="applicable"):
        return dict(label=label,applicability=app,reason_code=code,reason=reason,evidence=evidence)
    if practice is False:
        return result("pass","rule_not_applicable","任务明确声明该对象不是练习盒。","not_applicable")
    if practice is not True:
        return result("ambiguous","practice_box_unconfirmed","任务未提供可信的练习盒身份声明。","unknown")
    context=meta.get("material_context",{})
    identities={context[mid]["component_id"] for mid,_ in seen if context.get(mid,{}).get("component_id")}
    if len(identities)>1:
        return result("ambiguous","placement_unconfirmed","材料属于不同组件，无法唯一绑定到待审核练习盒。")
    if "present" in checked["package"]:
        return result("pass","model_on_package","外包装可定位型号，任一大小分支均满足。")
    if "present" in checked["tag"]:
        return result("ambiguous","small_box_undefined","已确认附签有型号，尚无外包装型号足以单独确认通过。采用附签例外需要澄清“较小”的范围或判别方法。")
    def all_faces(entries):
        # A clear panel proves absence on the depicted face only. Numbered
        # complete-view series can establish coverage without assuming a size,
        # number of faces, or treating source page_index as a face number.
        totals={n for _,n in entries}
        numbers={i for i,_ in entries}
        if len(totals)!=1 or None in totals or None in numbers:
            return False
        n=next(iter(totals))
        return n>0 and len(numbers)==n and min(numbers)==1 and max(numbers)==n
    if (members==seen and not checked["unknown"] and checked["package"]=={"absent"} and checked["tag"]=={"absent"}
            and all(all_faces(entries) for entries in coverage.values())):
        return result("reject","model_absent_on_both","已完整核验的外包装及附签字段区域均无型号，两种大小分支均不满足。")
    required=meta.get("required_faces")
    front_only=required is None or (isinstance(required,list) and required and all(v=="front" for v in required))
    if members==seen and len(members)==2 and front_only and all(len(v)==1 for v in coverage.values()):
        front_carriers=set()
        for f in facts:
            key=(f.source.material_id,f.source.page_index)
            view=context.get(f.source.material_id,{})
            if (key in members and f.status=="absent" and f.complete_front_field and
                    view.get("source_type")=="photo" and view.get("face_id")=="front" and
                    view.get("is_standard_front_view") is True):
                front_carriers.add(f.carrier)
        if front_carriers=={"package","tag"}:
            return result("reject","model_absent_on_both",
                          "材料和申报均确认标准正面，外包装及相连附签的完整字段区均无型号，两种大小分支均不满足。")
    return result("ambiguous","placement_unconfirmed","型号、载体位置或两个允许位置的完整检查范围尚未确认。")


def readiness():
    task=dict(rule_id="R060",rule_version="3.0",metadata={"scenario":{"is_practice_box":True}},
              materials=[dict(material_id="p",page_index=1,role="package_photos")])
    ref=Source(material_id="p",page_index=1)
    for carrier,label in (("package","pass"),("tag","ambiguous")):
        fact=Placement(source=ref,carrier=carrier,status="present",regions=[],basis="probe",value="A2")
        if evaluate(task,[fact])["label"]!=label:
            raise ValueError("R060 readiness failed")
