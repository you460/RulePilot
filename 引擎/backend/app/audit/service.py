"""Synchronous manual audits with atomic, per-audit idempotent runs."""
from dataclasses import asdict
from datetime import datetime, timezone
import hashlib
import json
from uuid import uuid4
from pydantic import ValidationError
from app.protocol.errors import ProtocolError
from app.protocol.validation import validate_semantics
from app.rules import b001
from app.rules.b001_facts import Metadata
from app.rules.b001_normalization import parse_date
from .extractors import ManualFactExtractor
from .models import AuditDetail, AuditSummary, RunResult
from .storage import AuditStore

ARTIFACT_VERSION = "dev-b001-manual-no-build-v1"

class AuditError(Exception):
    def __init__(self, code, status=422):
        self.code, self.status = code, status
        super().__init__(code)

def encode(value):
    return json.dumps(value, ensure_ascii=False, allow_nan=False, sort_keys=True,
                      separators=(",", ":"))

def now():
    return datetime.now(timezone.utc).isoformat()

class AuditService:
    def __init__(self, store: AuditStore, extractor=None):
        self.store = store
        self.extractor = extractor if extractor is not None else ManualFactExtractor()

    def create(self, request):
        task = request.task
        if task.get("rule_id") != "B001":
            raise AuditError("unsupported_rule")
        if task.get("rule_version") not in ("3.0", "3.1"):
            raise AuditError("unsupported_rule_version")
        try:
            validate_semantics("input", task)
            parse_date(task["review_date"])
            Metadata.model_validate(task["metadata"])
            facts = self.extractor.extract(request.facts)
            # Existing frozen engine binder; no duplicated business/source logic.
            b001._bind(task, facts)
            task_json, facts_json = encode(task), encode(facts.model_dump())
        except ProtocolError as exc:
            raise AuditError("protocol_unavailable" if exc.stage == "source"
                             else "invalid_official_task",
                             503 if exc.stage == "source" else 422) from exc
        except (ValidationError, ValueError, TypeError):
            raise AuditError("invalid_manual_facts_or_context") from None
        digest = hashlib.sha256(encode([task, facts.model_dump()]).encode("utf-8")).hexdigest()
        with self.store.transaction() as conn:
            previous = conn.execute("SELECT * FROM audits WHERE request_key=?",
                                    (request.request_key,)).fetchone()
            if previous:
                if previous["payload_sha256"] != digest:
                    raise AuditError("idempotency_key_conflict", 409)
                return self._audit(previous), False
            aid = uuid4().hex
            conn.execute("INSERT INTO audits VALUES (?,?,?,?,?,?,?,?,?,?,?)",
                         (aid, request.request_key, digest, task["audit_unit_id"], "B001",
                          task["rule_version"], task["review_date"], "manual", now(),
                          task_json, facts_json))
            return self._audit(conn.execute("SELECT * FROM audits WHERE audit_id=?",
                                           (aid,)).fetchone()), True

    @staticmethod
    def _audit(row):
        return AuditDetail(**{k: row[k] for k in AuditSummary.model_fields},
                           task=json.loads(row["task_json"]), facts=json.loads(row["facts_json"]))

    def get_audit(self, aid):
        with self.store.connection() as conn:
            row = conn.execute("SELECT * FROM audits WHERE audit_id=?", (aid,)).fetchone()
            if row is None:
                raise AuditError("audit_not_found", 404)
            return self._audit(row)

    def list_audits(self, limit=50, offset=0):
        with self.store.connection() as conn:
            rows = conn.execute("SELECT * FROM audits ORDER BY created_at,audit_id LIMIT ? OFFSET ?",
                                (limit, offset)).fetchall()
            return [AuditSummary(**{k: row[k] for k in AuditSummary.model_fields}) for row in rows]

    @staticmethod
    def _run(conn, rid):
        row = conn.execute(
            """SELECT r.*,a.input_mode,p.prediction_json,i.report_json
               FROM runs r JOIN audits a ON a.audit_id=r.audit_id
               JOIN predictions p ON p.run_id=r.run_id
               JOIN internal_reports i ON i.run_id=r.run_id WHERE r.run_id=?""", (rid,)).fetchone()
        if row is None:
            raise AuditError("run_not_found", 404)
        return RunResult(**{k: row[k] for k in (
            "run_id", "audit_id", "input_mode", "execution_status", "label",
            "artifact_version", "created_at")},
            artifact_origin="internal_development_not_built",
            prediction=json.loads(row["prediction_json"]),
            internal_report=json.loads(row["report_json"]))

    def get_run(self, rid):
        with self.store.connection() as conn:
            return self._run(conn, rid)

    def execute(self, aid, request):
        # Serializes duplicate callers across connections/processes. No external side effects.
        # If the process dies before commit, no run is published; retry may recompute.
        with self.store.transaction() as conn:
            row = conn.execute("SELECT * FROM audits WHERE audit_id=?", (aid,)).fetchone()
            if row is None:
                raise AuditError("audit_not_found", 404)
            previous = conn.execute("SELECT run_id FROM runs WHERE audit_id=? AND request_key=?",
                                    (aid, request.request_key)).fetchone()
            if previous:
                return self._run(conn, previous["run_id"]), False
            task, facts = json.loads(row["task_json"]), json.loads(row["facts_json"])
            rid = uuid4().hex
            report = b001.evaluate_b001(task, facts, artifact_version=ARTIFACT_VERSION, trace_id=rid)
            try:
                validate_semantics("output", report.prediction, task=task,
                                   expected_artifact_version=ARTIFACT_VERSION)
            except ProtocolError as exc:
                raise AuditError("protocol_unavailable" if exc.stage == "source"
                                 else "invalid_engine_prediction",
                                 503 if exc.stage == "source" else 500) from exc
            body = asdict(report)
            prediction = body.pop("prediction")
            self.store.insert_result(conn, (
                rid, aid, request.request_key, prediction["execution_status"], prediction["label"],
                ARTIFACT_VERSION, now()), encode(prediction), encode(body))
            return self._run(conn, rid), True
