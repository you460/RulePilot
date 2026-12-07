"""Compare independently sourced identity fields without pooling unrelated pages."""
from itertools import combinations
from typing import Literal

from app.rules.b001_facts import StrictModel, Source
from app.rules.b001_normalization import normalize_model, normalize_text


class Anchor(StrictModel):
    key: Literal["number","model","contact"]
    value: str | None
    source: Source


class IdentityPage(StrictModel):
    kind: Literal["package","certificate","annex","unknown"]
    source: Source
    first: bool | None
    first_source: Source | None
    voided: bool | None
    status_source: Source | None
    complete: bool
    anchors: list[Anchor]
    certificate_body_unread: bool = False
    digest: str
    basis: str


def values(page,key):
    return {a.value for a in page.anchors if a.key==key and a.value}


def absent(page,key):
    entries=[a for a in page.anchors if a.key==key]
    return (bool(entries) and all(a.value=="" for a in entries)) or (page.complete and not entries)


def number_check(packages,first,declared):
    numbers={n for page in packages+first for n in values(page,"number")}
    if declared:
        numbers.add(declared)
    if len(numbers)>1:
        return "reject","material_number_mismatch","已确认的材料编号之间存在差异。"
    for group in (packages,first):
        if group and all(absent(p,"number") for p in group):
            return "reject","number_field_absent","规定载体的完整区域缺少材料编号。"
    if declared and all(any(values(p,"number")=={declared} for p in group) for group in (packages,first)):
        return "pass","three_sources_match","包装、证明首页和申报的材料编号完全一致。"
    return "ambiguous","three_sources_unconfirmed","三方中仍有编号或首页身份未确认。"


def anchor_check(photos,annexes):
    if not photos or not annexes:
        return "ambiguous","photo_or_annex_unconfirmed","缺少可以确认的包装实拍图或证明附图。"
    results=set()
    for photo in photos:
        for annex in annexes:
            equal=True
            mismatch=False
            for key in ("model","number"):
                a,b=values(photo,key),values(annex,key)
                if key=="model":
                    a,b=({normalize_model(v) for v in group} for group in (a,b))
                if absent(photo,key) or absent(annex,key):
                    mismatch=True
                if len(a)==len(b)==1 and a!=b:
                    mismatch=True
                equal &= len(a)==len(b)==1 and a==b
            results.add("reject" if mismatch else "pass" if equal else "ambiguous")
    if results=={"pass"}:
        return "pass","both_anchors_match","两张图各自的主型号与材料编号均匹配。"
    if results=={"reject"}:
        return "reject","anchors_mismatch","文字锚点不一致，或完整检查区域缺少必需字段。"
    return "ambiguous","anchor_pair_unconfirmed","目标字段的绑定或完整配对尚未确认。"


def conflict_check(certificates):
    if not certificates:
        return "ambiguous","certificates_unconfirmed","没有可核对的证明文件。"
    # Merge both kinds of identity evidence transitively. This also handles
    # a duplicate scan under another ID before its sibling page appears.
    groups=[]
    for page,doc in certificates:
        keys={("image",page.digest),doc}
        members=[page]
        remaining=[]
        for existing,items in groups:
            if keys & existing:
                keys.update(existing)
                members.extend(items)
            else:
                remaining.append((existing,items))
        groups=remaining+[(keys,members)]
    records=[]
    for _,pages in groups:
        statuses={p.voided for p in pages if p.voided is not None}
        if statuses=={True}:
            continue
        ids=set().union(*(values(p,"number") for p in pages))
        contacts=set().union(*(values(p,"contact") for p in pages))
        records.append((statuses=={False},ids,contacts))
    uncertain=any(len(ids)>1 or len(names)>1 for _,ids,names in records)
    for (active,a,x),(other,b,y) in combinations(records,2):
        if len(a)==len(b)==1 and a!=b:
            continue
        if len(x)==len(y)==1 and x==y:
            continue
        if active and other and len(a)==len(b)==len(x)==len(y)==1 and a==b and x!=y:
            return "ambiguous","same_number_contact_conflict","两份未作废证明使用相同材料编号，但联系方名称不同。"
        uncertain=True
    if uncertain:
        return "ambiguous","certificate_pair_unconfirmed","编号、主体名称、文件归属或作废状态不足以排除冲突。"
    return "pass","no_active_contact_conflict","提交的证明中未形成同号且主体不同的有效文件对。"


def evaluate_identity(rule,quote,task,facts):
    if (task["rule_id"],task["rule_version"])!=(rule,"3.0"):
        raise ValueError("unsupported rule")
    meta=task["metadata"]
    contexts=meta.get("material_context") or {}
    packages,photos,first,annexes,certs,evidence=[],[],[],[],[],[]
    unidentified_cert=False
    for mat,page in zip(task["materials"],facts,strict=True):
        def cite(source,text):
            if (source.material_id,source.page_index)!=(mat["material_id"],mat["page_index"]):
                raise ValueError("source outside material")
            item=dict(source.model_dump(exclude_none=True),rule_quote=quote,fact=text)
            if item not in evidence:
                evidence.append(item)
        info=contexts.get(mat["material_id"]) if isinstance(contexts,dict) else None
        info=info if isinstance(info,dict) else {}
        if mat["role"] not in {"certificate_pages","package_photos"}:
            continue
        cite(page.source,page.basis)
        if page.first_source:
            cite(page.first_source,"证件页别据印刷标题或页号确认。")
        if page.status_source:
            cite(page.status_source,"已作废。" if page.voided else "已核验未作废状态。")
        for a in page.anchors:
            cite(a.source,f"{a.key} 字段："+(a.value if a.value is not None else "未确认"))
        if page.kind=="package" and mat["role"]=="package_photos":
            packages.append(page)
            if info.get("source_type")=="photo":
                photos.append(page)
        if mat["role"]=="certificate_pages":
            unidentified_cert |= page.kind=="unknown" or page.certificate_body_unread
            if page.kind=="annex":
                annexes.append(page)
            if page.kind=="certificate":
                if page.first is True:
                    first.append(page)
                doc=info.get("document_id")
                key=("doc",doc) if isinstance(doc,str) and doc else ("image",page.digest)
                certs.append((page,key))
    if rule=="R049":
        declared=meta.get("declared_material_number")
        outcome=number_check(packages,first,normalize_text(declared) if isinstance(declared,str) else None)
    elif rule=="R053":
        outcome=anchor_check(photos,annexes)
    else:
        outcome=conflict_check(certs)
        if unidentified_cert and outcome[0]=="pass":
            outcome=("ambiguous","certificate_pair_unconfirmed","尚有未确认的证明材料。")
    label,code,reason=outcome
    return dict(label=label,reason_code=code,reason=reason,applicability="applicable",evidence=evidence)
