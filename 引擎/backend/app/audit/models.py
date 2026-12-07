"""HTTP envelopes; official task/prediction dictionaries remain governed by A1."""
from typing import Any, Literal
from pydantic import BaseModel, ConfigDict, Field
from app.rules.b001_facts import B001Facts

class Model(BaseModel):
    model_config = ConfigDict(extra="forbid", strict=True, allow_inf_nan=False)

class CreateAudit(Model):
    request_key: str = Field(min_length=1, max_length=128, pattern=r"^[A-Za-z0-9_.:-]+$")
    input_mode: Literal["manual"] = "manual"
    task: dict[str, Any]
    facts: dict[str, Any]

class CreateRun(Model):
    request_key: str = Field(min_length=1, max_length=128, pattern=r"^[A-Za-z0-9_.:-]+$")

class AuditSummary(Model):
    audit_id: str
    audit_unit_id: str
    rule_id: Literal["B001"]
    rule_version: Literal["3.0", "3.1"]
    review_date: str
    input_mode: Literal["manual"]
    created_at: str

class AuditDetail(AuditSummary):
    task: dict[str, Any]
    facts: B001Facts

class AuditList(Model):
    items: list[AuditSummary]

class InternalReport(Model):
    review_date: str
    findings: list[dict[str, Any]]
    uncertainties: list[str]
    errors: list[str]

class RunResult(Model):
    run_id: str
    audit_id: str
    input_mode: Literal["manual"]
    execution_status: Literal["completed", "error"]
    label: Literal["pass", "reject", "ambiguous"] | None
    artifact_version: str
    artifact_origin: Literal["internal_development_not_built"]
    created_at: str
    prediction: dict[str, Any]
    internal_report: InternalReport

class ErrorInfo(Model):
    code: str
    message: str

class ErrorResponse(Model):
    error: ErrorInfo
