"""Package text and printed model-prefix evidence for the conditional rules."""
import re

from app.rules.b001_facts import Source, StrictModel
from app.rules.b001_normalization import normalize_text
from app.rules.f06_warn import WarningPanel


class Prefix(StrictModel):
    source: Source
    text: str | None


class ConditionPage(StrictModel):
    source: Source
    package: bool
    complete: bool
    panels: list[WarningPanel]
    prefixes: list[Prefix]
    basis: str


def result(label,code,reason,evidence,applicability="applicable"):
    return dict(label=label,reason_code=code,reason=reason,evidence=evidence,applicability=applicability)


def bind(rule,quote,task,pages):
    if (task["rule_id"],task["rule_version"])!=(rule,"3.0"):
        raise ValueError("unsupported rule")
    bound=[]
    evidence=[]
    for material,page in zip(task["materials"],pages,strict=True):
        def cite(source,text):
            if (source.material_id,source.page_index)!=(material["material_id"],material["page_index"]):
                raise ValueError("evidence outside material page")
            item=dict(source.model_dump(exclude_none=True),rule_quote=quote,fact=text)
            if item not in evidence:
                evidence.append(item)
        cite(page.source,page.basis)
        if material["role"] not in ({"package_photos","product_photos","tag_photos"} if rule=="R058" else {"package_photos"}):
            continue
        bound.append(page)
        if rule=="R058":
            for p in page.prefixes:
                cite(p.source,"可辨型号开头："+p.text if p.text is not None else "型号前缀无法完整辨认。")
        else:
            for panel in page.panels:
                for row in panel.readings:
                    cite(row.source,"包装可见文案："+row.text)
    return bound,evidence


def complete(pages):
    return bool(pages) and all(p.package and p.complete for p in pages)


def item_text(text):
    value=text.strip(" ：:、，,；;。")
    if not value or re.search("详见|参见|见背面|见说明|另附|未列出|待填写|请阅读|请参阅|以.+为准|^注意|^无$|^暂无$",value):
        return False
    if re.search("[:：]",value):
        return False
    return bool(re.search(r"[A-Za-z\u4e00-\u9fff]",value))


def contents(panel):
    rows=sorted(panel.readings,key=lambda r:r.source.bbox[1])
    for i,row in enumerate(rows):
        text=normalize_text(row.text)
        m=re.fullmatch(r"内含物(?:清单)?\s*[:：]\s*(.*)",text)
        if m and item_text(m[1]):
            return True
        if not ((m and not m[1].strip()) or text in {"内含物","内含物清单"}):
            continue
        if i+1<len(rows):
            following=rows[i+1]
            a,b=row.source.bbox,following.source.bbox
            if not (b[1]>=a[3] and b[1]-a[3]<=4*(a[3]-a[1]) and -.025<=b[0]-a[0]<=.13):
                continue
            # Bind indented/unambiguously enumerated items to the heading.
            s=normalize_text(following.text)
            marker=re.match(r"^(?:[•●·-]|[0-9]+[.)、])\s*",s)
            if (marker or b[0]>a[0]+.015 or re.search("[、，,]",s)) and item_text(s[marker.end():] if marker else s):
                return True
    return False
