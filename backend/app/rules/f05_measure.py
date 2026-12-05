"""Source-bound observations for package colour and relative-size checks."""
from typing import Literal

from pydantic import Field

from .b001_facts import Source, StrictModel


class ColourDot(StrictModel):
    source: Source
    colour: Literal["blue", "yellow", "other", "uncertain"]


class HeightGroup(StrictModel):
    source: Source
    badge: Source
    characters: list[Source] = Field(min_length=1)
    badge_height: int = Field(gt=0)
    character_height: int = Field(gt=0)


class MeasurePage(StrictModel):
    source: Source
    panel: Source | None = None
    colour_visible: bool = False
    panel_complete: bool = False
    dots: list[ColourDot] = Field(default_factory=list)
    group: HeightGroup | None = None
    basis: str = ""


def pages(task, facts, rule):
    if (task["rule_id"], task["rule_version"]) != (rule, "3.0"):
        raise ValueError("unsupported rule or version")
    for material, page in zip(task["materials"], facts, strict=True):
        refs = [page.source, page.panel, *(dot.source for dot in page.dots)]
        if page.group:
            refs.extend([page.group.source, page.group.badge, *page.group.characters])
        key = material["material_id"], material["page_index"]
        if any(ref and (ref.material_id, ref.page_index) != key for ref in refs):
            raise ValueError("observation outside source page")
        yield material, page


def cite(ref, fact, quote):
    return dict(ref.model_dump(exclude_none=True), fact=fact, rule_quote=quote)


def result(label, code, reason, evidence, applicability="applicable"):
    return dict(label=label, reason_code=code, reason=reason, evidence=evidence, applicability=applicability)
