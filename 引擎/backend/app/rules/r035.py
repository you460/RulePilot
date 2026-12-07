"""R035 checks the sentences required by the explicitly declared language mode."""
import re

from app.rules.b001_facts import Source, StrictModel
from app.rules.b001_normalization import normalize_text

QUOTE = "language_mode 为中文时须有“保持干燥”；为英文时须有“Keep dry”；为双语时两句都须有。英文大小写按原文精确比较。"
REQUIRED = {"中文": ("保持干燥",), "英文": ("Keep dry",), "双语": ("保持干燥", "Keep dry")}
ROLES = {"package_photos", "instruction_photos"}


class Reading(StrictModel):
    source: Source
    text: str


class LanguagePage(StrictModel):
    source: Source
    complete: bool
    readings: list[Reading]
    basis: str


def evaluate(task, facts):
    if (task["rule_id"],task["rule_version"]) != ("R035","3.0"):
        raise ValueError("unsupported rule")
    value = task["metadata"].get("language_mode")
    mode = normalize_text(value) if isinstance(value,str) else None
    required = REQUIRED.get(mode)
    members = {(m["material_id"],m["page_index"]) for m in task["materials"] if m["role"] in ROLES}
    complete = set()
    evidence = []
    found = set()
    unresolved = set()
    for page in facts:
        src = page.source
        key = (src.material_id,src.page_index)
        if key not in members:
            continue
        evidence.append(dict(src.model_dump(exclude_none=True),fact=page.basis,rule_quote=QUOTE))
        if page.complete:
            complete.add(key)
        for reading in page.readings:
            if (reading.source.material_id,reading.source.page_index)!=key:
                raise ValueError("reading outside source page")
            evidence.append(dict(reading.source.model_dump(exclude_none=True),
                                 fact=f"完整行两次读数一致：“{reading.text}”。",rule_quote=QUOTE))
            # Final sentence punctuation delimits the phrase. Internal characters
            # and capitalization remain part of the comparison.
            for part in re.split(r"[。!?！？;；]|\.(?=\s|$)|\s+/\s+",normalize_text(reading.text)):
                clause=re.sub(r"^(?:警示|提示|注意|Warning|Notice)\s*:\s*","",part.strip())
                found.add(clause)
                # A phrase embedded in longer text needs its context resolved.
                unresolved.update(v for v in REQUIRED["双语"] if v in clause and v!=clause)
    def result(label,code,reason,app="applicable"):
        return dict(label=label,applicability=app,reason_code=code,reason=reason,evidence=evidence)
    if required is None:
        return result("ambiguous","language_mode_unknown","缺少可信的中文、英文或双语声明。","unknown")
    missing = [v for v in required if v not in found]
    if not missing:
        return result("pass","language_sentences_present",f"已确认{mode}声明要求的完整关键句。")
    if unresolved.intersection(missing):
        return result("ambiguous","language_text_unconfirmed","可见文本含相关字串，但无法确认其作为独立关键句的语境。")
    if members and complete==members:
        return result("reject","language_sentence_missing",f"{mode}声明所需的“{'、'.join(missing)}”未见于完整可读的检查范围。")
    return result("ambiguous","language_text_unconfirmed",f"未能确认“{'、'.join(missing)}”，仍有检查范围不可读或无法定位。")


def readiness():
    ref=Source(material_id="probe",page_index=1)
    task=dict(rule_id="R035",rule_version="3.0",metadata={"language_mode":"英文"},
              materials=[dict(material_id="probe",page_index=1,role="package_photos")])
    for text,label in (("Keep dry","pass"),("keep dry","reject")):
        page=LanguagePage(source=ref,complete=True,readings=[Reading(source=ref,text=text)],basis="probe")
        if evaluate(task,[page])["label"]!=label:
            raise ValueError("R035 readiness failed")
