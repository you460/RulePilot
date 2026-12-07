"""Facts and evidence shared by the F04 geometry rules."""
from typing import Literal

from pydantic import Field
from .b001_facts import Source, StrictModel


class CarrierPage(StrictModel):
    source: Source
    carrier: Literal["unknown", "attached", "detached", "package"] = "unknown"
    number: Source | None = None
    regions: dict[str, Source] = Field(default_factory=dict)


class BadgePage(StrictModel):
    source: Source
    face: Source | None = None
    badge: Source | None = None
    badge_y_sum: int | None = None
    face_y_sum: int | None = None


def cite(evidence, source, fact, quote):
    evidence.append(dict(source.model_dump(exclude_none=True), fact=fact, rule_quote=quote))


def finish(decision, evidence):
    label, code, reason = decision
    return dict(label=label, reason_code=code, reason=reason, applicability="applicable", evidence=evidence)


def check(task, rule):
    if (task["rule_id"], task["rule_version"]) != (rule, "3.0"):
        raise ValueError("unsupported rule or version")
