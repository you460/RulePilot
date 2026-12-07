"""Use page-bound, corroborated warning text and its panel of origin."""
import re

from app.rules.b001_facts import Source, StrictModel
from app.rules.r035 import Reading


class WarningPanel(StrictModel):
    source: Source
    complete: bool
    readings: list[Reading]


class WarningPage(StrictModel):
    source: Source
    package: bool
    complete: bool
    panels: list[WarningPanel]
    basis: str


def wrapped(panel):
    rows = sorted(panel.readings,key=lambda r:r.source.bbox[1])
    for reading in rows:
        yield reading.text
    if not panel.complete:
        return
    # Only consecutive left-aligned text bands inside one fully explained panel.
    sequence = ""
    previous = None
    for reading in rows:
        box = reading.source.bbox
        if previous is None or box[1]<previous[3] or abs(box[0]-previous[0])>.025 or box[1]-previous[3]>2.6*(previous[3]-previous[1]):
            sequence = ""
        sequence += reading.text
        yield sequence
        previous = box


def evaluate_warning(rule,quote,task,facts):
    if (task["rule_id"],task["rule_version"]) != (rule,"3.0"):
        raise ValueError("unsupported rule")
    evidence,groups,all_clauses=[],{},set()
    complete,seen,phrase=True,False,False
    for index,(mat,page) in enumerate(zip(task["materials"],facts,strict=True)):
        if mat["role"]!="package_photos":
            if rule=="R031":
                evidence.append(dict(material_id=mat["material_id"],page_index=mat["page_index"],
                                     fact="所提交材料不是包装图，无法核验包装上的练习警示。",rule_quote=quote))
            continue
        def cite(src,text):
            if (src.material_id,src.page_index)!=(mat["material_id"],mat["page_index"]):
                raise ValueError("warning outside source")
            item=dict(src.model_dump(exclude_none=True),fact=text,rule_quote=quote)
            if item not in evidence:
                evidence.append(item)
        cite(page.source,page.basis)
        complete &= page.package and page.complete
        if not page.package:
            continue
        seen=True
        ids=set()
        clauses=set()
        for panel in page.panels:
            cite(panel.source,"独立的包装文字区域。")
            for reading in panel.readings:
                cite(reading.source,"包装文字区域读数："+reading.text)
                for part in re.split(r"[。！？!?；;，,]",reading.text):
                    clause=re.sub(r"^(?:安全警示|安全提示|运输提示|使用说明|警示语|警示|提示|注意)[:：]\s*","",part.strip())
                    clauses.add(re.sub(r"^(?:本产品|本商品|本品)","",clause))
                identifier=re.fullmatch(r"(?:包装编号|PACKAGE\s+ID)[:：]\s*([A-Za-z0-9-]+)",reading.text)
                if identifier:
                    ids.add(identifier[1])
            phrase |= any("仅供练习使用" in s for s in wrapped(panel))
        key=("package",next(iter(ids))) if len(ids)==1 else ("page",index)
        groups.setdefault(key,set()).update(clauses)
        all_clauses.update(clauses)
    complete &= seen
    def result(label,code,reason):
        return dict(label=label,applicability="applicable",reason_code=code,reason=reason,evidence=evidence)
    if rule=="R031":
        if phrase:
            return result("pass","practice_warning","包装上可定位完整的六字警示。")
        if complete:
            return result("reject","practice_warning_missing","完整检查范围未出现规定的六字警示。")
    elif rule=="R032":
        pair={"仅供室内使用","适合室外长期放置"}
        if any(pair<=group for group in groups.values()):
            return result("reject","contradictory_warning","同一包装同时出现两句相互矛盾的限制文案。")
        unresolved=any(p in clause and p!=clause for clause in all_clauses for p in pair
                       if not clause.startswith(("不"+p,"并非"+p)))
        if complete and not unresolved and (not pair<=all_clauses or all(k[0]=="package" for k in groups)):
            return result("pass","no_warning_conflict","完整可读包装中未见两句同包并存。")
    else:
        good="请勿倒置" in all_clauses
        bad=bool({"请倒置","倒置"} & all_clauses)
        if good and not bad:
            return result("pass","negation_present","已读到完整的请勿倒置警示。")
        if complete and not good and not any("请勿倒置" in clause for clause in all_clauses):
            return result("reject","negation_missing","完整检查范围未见规定的否定警示。")
    return result("ambiguous","warning_unconfirmed","范围、遮挡、包装关联或相互冲突的文字仍影响判定。")
