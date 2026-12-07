"""Internal B001 facts, separate from the unchanged official task/output schemas."""
from typing import Literal
from pydantic import BaseModel, ConfigDict, Field, model_validator


class StrictModel(BaseModel):
    model_config = ConfigDict(extra="forbid", strict=True, frozen=True, allow_inf_nan=False)


class Source(StrictModel):
    material_id: str = Field(min_length=1, max_length=128)
    page_index: int = Field(ge=1)
    bbox: list[float] | None = Field(default=None, min_length=4, max_length=4)

    @model_validator(mode="after")
    def valid_box(self):
        if self.bbox is not None:
            x1, y1, x2, y2 = self.bbox
            if not (0 <= x1 < x2 <= 1 and 0 <= y1 < y2 <= 1):
                raise ValueError("invalid normalized bbox")
        return self


class TextFact(StrictModel):
    status: Literal["value", "absent", "unreadable", "unknown"]
    value: str | None

    @model_validator(mode="after")
    def consistent(self):
        if self.status == "value":
            if self.value is None or not self.value.strip():
                raise ValueError("value requires visible nonblank text")
        elif self.value is not None:
            raise ValueError("non-value observation must not guess text")
        return self


class MaterialFact(StrictModel):
    source: Source
    access: Literal["ok", "error"]
    content_kind: Literal["package", "tag", "certificate", "other", "unknown"]
    source_type: Literal["photo", "design", "render", "unknown"]
    inspection: Literal["complete", "incomplete", "unknown"]
    single_package_only: bool = False
    repeated_record_fields: bool = False


class Record(StrictModel):
    record_id: str = Field(min_length=1, max_length=128)
    # Local resource guard, NOT an official per-fact business limit.
    sources: list[Source] = Field(min_length=1, max_length=64)
    field_sources: dict[str, list[Source]] = Field(default_factory=dict)

    @model_validator(mode="after")
    def bounded_field_sources(self):
        if len(self.field_sources) > 16 or any(
                key not in type(self).model_fields or key in {"sources", "field_sources", "record_id"}
                or not refs or len(refs) > 64 for key, refs in self.field_sources.items()):
            raise ValueError("invalid or excessive field source mapping")
        return self
    scope_complete: bool
    voided: Literal["yes", "no", "unknown"]


class LabelFact(Record):
    model: TextFact
    model_occluded: bool = False

    @model_validator(mode="after")
    def grounded_occlusion(self):
        if self.model_occluded and (self.model.status != "unreadable" or not any(
                s.bbox is not None for s in self.field_sources.get("model", []))):
            raise ValueError("model occlusion requires an unreadable value and its observed region")
        return self

    material_number: TextFact
    carrier: Literal["outer_package", "fixed_tag", "other", "unknown"]
    printed_or_pasted: bool | None
    attachment: Literal["attached", "detached", "unknown"]
    connection_visible: bool | None
    connection_source: Source | None = None


class CertificateFact(Record):
    material_number: TextFact
    covered_models_status: Literal["value", "absent", "unreadable", "unknown"]
    covered_models: list[str] | None
    start_date: TextFact
    end_date: TextFact

    @model_validator(mode="after")
    def coverage(self):
        if self.covered_models_status == "value":
            if not self.covered_models or any(not x.strip() for x in self.covered_models):
                raise ValueError("coverage requires complete visible model strings")
        elif self.covered_models is not None:
            raise ValueError("unknown coverage cannot contain guessed models")
        return self


class B001Facts(StrictModel):
    materials: list[MaterialFact] = Field(max_length=100)
    labels: list[LabelFact] = Field(max_length=100)
    certificates: list[CertificateFact] = Field(max_length=100)

    @model_validator(mode="after")
    def unique_records(self):
        records = [*self.labels, *self.certificates]
        # Count every occurrence, including duplicate references; never deduplicate the budget.
        if len(self.materials) + sum(len(r.sources) + sum(map(len, r.field_sources.values())) +
               int(getattr(r, "connection_source", None) is not None) for r in records) > 800:
            raise ValueError("local total source-reference budget exceeded")
        ids = [r.record_id for r in [*self.labels, *self.certificates]]
        if len(ids) != len(set(ids)):
            raise ValueError("record IDs must be unique; retain duplicates under distinct IDs")
        return self


class Metadata(BaseModel):
    # Unrelated official metadata is allowed but never used to infer B001 facts.
    model_config = ConfigDict(extra="ignore", strict=True, allow_inf_nan=False)
    market: str | None = None
    category: str | None = None
    power_mode: str | None = None
    declared_model: str | None = None
    package_longest_edge_mm: float | None = Field(default=None, gt=0)
