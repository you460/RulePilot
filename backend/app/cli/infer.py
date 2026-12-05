"""B001 batch adapter. The launcher selects a previously captured build receipt."""
from dataclasses import asdict
import io
import os
from pathlib import Path
from time import perf_counter
from uuid import uuid4

from app.protocol.io import dumps, loads, read_jsonl, write_jsonl
from app.protocol.validation import validate_semantics
from app.security.path_policy import PathPolicy, authorize_output, create_output
from .official import official_root
from .runtime import ARTIFACT_KEYS, RULE_FACTS_CONTRACTS, BuildError, MAX_BYTES, read_bytes, safe_path, sha


def tasks_from(data):
    def check(row, line):
        validate_semantics("input", row, line=line)
    tasks = read_jsonl(io.BytesIO(data), check=check)
    if len({t["audit_unit_id"] for t in tasks}) != len(tasks):
        raise BuildError("duplicate_input_unit")
    return tasks


def evaluate(task, facts, versions, trace_id):
    from app.rules.b001 import evaluate_b001
    return evaluate_b001(task, facts, artifact_version=versions[task["rule_version"]], trace_id=trace_id)


def execute_tasks(job, versions):
    """Invoked by the verified child inside its runtime locks and import guard."""
    from .b001_extract import extract, ExtractionFailure
    data = read_bytes(job["input"])
    if sha(data) != job["input_sha256"]:
        raise BuildError("input_changed")
    selected = None
    if "targets" in job:
        from .annotate import targets_from
        target_bytes = read_bytes(job["targets"])
        if sha(target_bytes) != job["targets_sha256"]:
            raise BuildError("targets_changed")
        selected = {}
        for target in targets_from(target_bytes):
            selected.setdefault(target["audit_unit_id"], set()).add((target["material_id"], target["page_index"]))
    records = []
    for task in tasks_from(data):
        if selected is not None and task["audit_unit_id"] not in selected:
            continue
        version = task["rule_version"]
        trace = dict(audit_unit_id=task["audit_unit_id"], rule_id=task["rule_id"],
                     rule_version=version, trace_id=uuid4().hex, observations=[])
        records.append(trace)
        key = ARTIFACT_KEYS.get((task["rule_id"], version))
        if key not in versions or (selected is not None and task["rule_id"] not in {"B001","R050"}):
            trace["failure"] = "no_executed_manifest_entry"
            continue
        started = perf_counter()
        try:
            if task["rule_id"] in RULE_FACTS_CONTRACTS or task["rule_id"] in {"R019", "R020", "R013", "R015", "R016", "R017", "R018", "R005", "R007", "R008", "R010", "R014", "R021", "R026", "R035", "R041", "R048", "R009", "R011", "R012", "R001", "R004", "R002", "R006", "R003", "R050", "R060","R022","R023","R024"}:
                from .r007 import inspect_task
                row = inspect_task(task, job, trace, versions[key])
            else:
                options = {"review_evidence": True} if version in job.get("b001_review_versions", ()) else {}
                facts = extract(task, Path(job["input"]).parent, job["output_root"], trace["observations"],
                            annotation_pages=selected[task["audit_unit_id"]] if selected is not None else (), **options)
                report = evaluate(task, facts, versions, trace["trace_id"])
                trace["facts"] = facts
                diagnostic = asdict(report)
                row = diagnostic.pop("prediction")
                trace["diagnostic"] = diagnostic
        except ExtractionFailure as exc:
            trace.update(failure=exc.code, failure_source=exc.source)
            row = {key: task[key] for key in ("audit_unit_id", "rule_id", "rule_version")}
            row.update(execution_status="error", label=None, applicability=None, evidence=[],
                       reason_code="execution_error", reason=exc.code, error_code=exc.code,
                       artifact_version=versions[key], trace_id=trace["trace_id"], cost_units=None)
        except Exception as exc:
            if selected is None:
                raise
            trace.update(failure="annotation_executor_failed", failure_type=type(exc).__name__)
            continue
        row["latency_ms"] = (perf_counter() - started) * 1000
        validate_semantics("output", row, task=task, expected_artifact_version=versions[key])
        trace["prediction"] = row
    return records


def write_result(policy, name, data):
    with authorize_output(policy, name) as token, create_output(token) as stream:
        stream.write(data)


def verified_batch(input_file, artifacts, out, targets_file=None, *, receipt_path=None):
    from .build import run_verified_build
    selected = receipt_path or os.environ.get("RULEPILOT_BUILD_RECEIPT")
    if not selected:
        raise BuildError("trusted_build_receipt_required")
    receipt_path = safe_path(selected)
    source = safe_path(input_file)
    root = safe_path(artifacts)
    output = Path(os.path.abspath(out))
    target = safe_path(output.parent)
    # Use disjoint host-controlled directories. Never publish in inputs, trust or artifacts.
    protected = (source.parent, root, receipt_path.parent, official_root())
    targets_path = safe_path(targets_file) if targets_file is not None else None
    if targets_path is not None:
        protected += (targets_path.parent,)
    if any(target.is_relative_to(p) or p.is_relative_to(target) for p in protected):
        raise BuildError("output_root_not_independent")
    if any(receipt_path.is_relative_to(p) for p in (source.parent, root) + ((targets_path.parent,) if targets_path else ())):
        raise BuildError("external_receipt_required")
    receipt = loads(read_bytes(receipt_path))
    if not isinstance(receipt, dict) or receipt.get("status") != "complete":
        raise BuildError("invalid_build_receipt")
    data = read_bytes(source)
    tasks = tasks_from(data)
    job = dict(input=str(source), input_sha256=sha(data), output_root=str(target))
    targets = None
    if targets_path:
        from .annotate import targets_from
        target_bytes = read_bytes(targets_path)
        targets = targets_from(target_bytes)
        job.update(targets=str(targets_path), targets_sha256=sha(target_bytes))
        units = {t["audit_unit_id"] for t in targets}
        tasks = [task for task in tasks if task["audit_unit_id"] in units]
    loaded, result = run_verified_build(root, config=receipt_path.with_name("config.json"),
                                        expected_root_sha256=receipt.get("root_sha256"), job=job)
    versions = dict(loaded.artifact_versions)
    records = result["records"]
    rows = []
    for task, trace in zip(tasks, records, strict=True):
        if trace["audit_unit_id"] != task["audit_unit_id"]:
            raise BuildError("worker_unit_mismatch")
        if "prediction" in trace:
            row = trace.pop("prediction")
            if row["audit_unit_id"] != task["audit_unit_id"] or row["trace_id"] != trace["trace_id"]:
                raise BuildError("worker_prediction_mismatch")
            rows.append(row)
        elif ARTIFACT_KEYS.get((task["rule_id"], task["rule_version"])) in versions and not (targets is not None and trace.get("failure")):
            raise BuildError("worker_prediction_missing")

    trace_data = dict(root_sha256=loaded.root_sha256, artifact_versions=versions,
                      input_sha256=job["input_sha256"], verified=result["verified"],
                      loaded_modules=result["loaded_modules"], records=records)
    if targets is not None:
        trace_data["targets_sha256"] = job["targets_sha256"]
    return source, target, output, tasks, targets, rows, trace_data


def infer(input_file, artifacts, out):
    source, target, output, tasks, _, rows, trace = verified_batch(input_file, artifacts, out)
    original = {task["audit_unit_id"]: task for task in tasks}
    versions = trace["artifact_versions"]

    def check(row, line):
        task = original[row["audit_unit_id"]]
        validate_semantics("output", row, task=task, expected_artifact_version=versions[ARTIFACT_KEYS[task["rule_id"], task["rule_version"]]], line=line)

    predictions = io.BytesIO()
    write_jsonl(predictions, rows, check=check)
    trace_name = output.name + "." + uuid4().hex + ".trace.json"
    trace_data = dumps(trace)
    with PathPolicy(source.parent, target, (), MAX_BYTES, MAX_BYTES) as policy:
        write_result(policy, trace_name, trace_data)
        write_result(policy, output.name, predictions.getvalue())
    return dict(predictions=len(rows), missing=len(tasks)-len(rows),
                errors=sum(r["execution_status"] == "error" for r in rows), trace=str(target / trace_name))
