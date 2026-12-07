"""Observed instruction rows with physical reading order and same-page evidence."""
from pydantic import Field
from .b001_facts import Source, StrictModel


class StepLine(StrictModel):
    text: str
    source: Source


class StepPage(StrictModel):
    source: Source
    section: str = ""
    complete: bool = False
    uncertain_steps: bool = False
    lines: list[StepLine] = Field(default_factory=list)
    basis: str


def result(label,code,reason,evidence,applicability="applicable"):
    return dict(label=label,reason_code=code,reason=reason,evidence=evidence,applicability=applicability)


def inspect_facts(task,facts,rule,quote):
    if (task["rule_id"],task["rule_version"]) != (rule,"3.0"):
        raise ValueError("unsupported rule")
    evidence=[]
    sections=[]
    for material,page in zip(task["materials"],facts,strict=True):
        key=material["material_id"],material["page_index"]
        for ref,text in [(page.source,page.basis)]+[(r.source,r.text) for r in page.lines]:
            if (ref.material_id,ref.page_index)!=key:
                raise ValueError("source outside page")
            evidence.append(dict(ref.model_dump(exclude_none=True),fact=text,rule_quote=quote))
        if material["role"] in {"instruction_photos","package_photos"} and page.section:
            sections.append((material,page))
    return evidence,sections
