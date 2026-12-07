"""Bound certificate fields and printed first-page identity."""
import re

from app.rules.b001_facts import StrictModel, Source
from app.rules.b001_normalization import normalize_model, normalize_text


class Entry(StrictModel):
    source: Source
    name: str
    value: str | None
    nonempty: bool | None = None


class FieldsPage(StrictModel):
    source: Source
    identified: bool
    first: bool | None
    pagination: Source | None
    complete: bool
    entries: list[Entry]
    basis: str


KEYS={"R043":"材料编号","R045":"覆盖型号","R047":"版本"}


def evaluate_fields(rule,quote,task,facts):
    if (task["rule_id"],task["rule_version"])!=(rule,"3.0"):
        raise ValueError("unsupported rule")
    evidence=[]
    decisions=[]
    meta=task["metadata"]
    target=meta.get("declared_model" if rule=="R045" else "required_document_version")
    target=normalize_text(target) if isinstance(target,str) else ""
    known_missing=[]
    models={}
    incomplete_lists=set()
    incomplete=False
    for material,page in zip(task["materials"],facts,strict=True):
        if material["role"]!="certificate_pages":
            continue
        def cite(src,text):
            if (src.material_id,src.page_index)!=(material["material_id"],material["page_index"]):
                raise ValueError("field outside source page")
            item=dict(src.model_dump(exclude_none=True),fact=text,rule_quote=quote)
            if item not in evidence:
                evidence.append(item)
        cite(page.source,page.basis)
        if page.pagination is not None:
            cite(page.pagination,"材料上的首页标识或印刷页码。")
        if not page.identified or (rule=="R043" and page.first is not True):
            incomplete |= not page.identified or page.first is None
            continue
        fields=[f for f in page.entries if f.name==KEYS[rule]]
        if not fields:
            known_missing.append(page.complete)
            incomplete |= not page.complete
            if rule=="R043" and page.complete:
                decisions.append(("reject","first_page_field_missing","完整首页没有材料编号字段。"))
        for entry in fields:
            val=entry.value
            if rule=="R043" and entry.nonempty is not None:
                cite(entry.source,"首页材料编号字段值区可见文字。" if entry.nonempty else "首页材料编号字段值区为空。")
                decisions.append(("pass","first_page_number_present","首页材料编号非空。") if entry.nonempty else
                                 ("reject","empty_field","首页材料编号为空。"))
                continue
            cite(entry.source,f"已定位{entry.name}，"+("值未确认。" if val is None else f"可辨文本为「{val}」。"))
            if val is None:
                incomplete=True
            elif not val:
                decisions.append(("reject","empty_field","规定字段可完整检查，值为空。"))
            elif rule=="R043":
                decisions.append(("pass","first_page_number_present","已确认首页有非空材料编号字段。"))
            elif rule=="R045":
                parts=[s.strip() for s in re.split("[、,，;；]",val)]
                if re.search(r"[*＊?？]|系列|全部型号|所有型号",val):
                    decisions.append(("reject","generic_model_scope","覆盖范围含通配符、系列名称或全型号说明。"))
                elif target and all(parts):
                    context=meta.get("material_context")
                    ctx=context.get(material["material_id"]) if isinstance(context,dict) else None
                    doc=ctx.get("document_id") if isinstance(ctx,dict) else None
                    key=("doc",doc) if isinstance(doc,str) and doc else ("page",material["material_id"],material["page_index"])
                    models.setdefault(key,set()).update(normalize_model(s) for s in parts)
                    if not page.complete:
                        incomplete_lists.add(key)
                else:
                    incomplete=True
            elif target:
                ok=normalize_text(val)==target
                decisions.append(("pass" if ok else "reject","version_exact" if ok else "version_mismatch",
                                  f"证件版本「{val}」，任务指定「{target}」。"))
            else:
                incomplete=True
    for key,names in models.items():
        ok=normalize_model(target) in names
        if not ok and key in incomplete_lists:
            incomplete=True
        if ok or not incomplete:
            decisions.append(("pass" if ok else "reject","model_listed" if ok else "model_not_listed",
                              "已逐项将覆盖型号与申报型号比对。"))
    for label,code,reason in decisions:
        if label=="reject":
            break
    else:
        if decisions and not incomplete:
            label,code,reason=decisions[0]
        elif known_missing and all(known_missing) and not decisions and not incomplete:
            label,code,reason="reject","field_missing","完整证件检查范围未见目标字段。"
        else:
            label,code,reason="ambiguous","certificate_field_unconfirmed","首页身份、证件字段或比较所需的申报值未确认。"
    return dict(label=label,applicability="applicable",reason_code=code,reason=reason,evidence=evidence)
