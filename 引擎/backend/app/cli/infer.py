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
    ocr_cache = {}
    answer_cache = {}
    glyph_cache = {}
    for task in tasks_from(data):
        if selected is not None and task["audit_unit_id"] not in selected:
            continue
        version = task["rule_version"]
        trace = dict(audit_unit_id=task["audit_unit_id"], rule_id=task["rule_id"],
                     rule_version=version, trace_id=uuid4().hex, observations=[])
        records.append(trace)
        key = ARTIFACT_KEYS.get((task["rule_id"], version))
        if key not in versions:
            trace["failure"] = "no_executed_manifest_entry"
            continue
        started = perf_counter()
        try:
            if task["rule_id"] in RULE_FACTS_CONTRACTS or task["rule_id"] in {"R019", "R020", "R013", "R015", "R016", "R017", "R018", "R005", "R007", "R008", "R010", "R014", "R021", "R026", "R035", "R041", "R048", "R009", "R011", "R012", "R001", "R004", "R002", "R006", "R003", "R050", "R060","R022","R023","R024"}:
                from .r007 import inspect_task
                row = inspect_task(task, job, trace, versions[key])
            else:
                options = {"review_evidence": True} if version in job.get("b001_review_versions", ()) else {}
                from app.rules.b001_requirements import THRESHOLDS
                trace["threshold_mm"] = THRESHOLDS[version]
                facts = extract(task, Path(job["input"]).parent, job["output_root"], trace["observations"],
                            annotation_pages=selected[task["audit_unit_id"]] if selected is not None else (),
                            ocr_cache=ocr_cache, artifact_version=versions[key], **options)
                report = evaluate(task, facts, versions, trace["trace_id"])
                if "package_replay" in job:
                    from .b001_model_fields import review_package
                    trace["local_label"] = report.prediction["label"]
                    report, facts, trace["package_replay"] = review_package(
                        task, facts, trace["observations"], report, job, answer_cache, versions)
                from .b001_proof_glyph import recheck
                report, facts, glyph_event = recheck(task, facts, trace["observations"], report, job, versions, glyph_cache)
                if glyph_event is not None:
                    trace["proof_glyph_review"] = glyph_event
                if (selected is None and report.prediction["label"] == "ambiguous"
                        and "B001" in job.get("vision_rules", ()) and (job.get("qwen_cache") or job.get("qwen_spool"))):
                    from .b001_visual_review import corroborate
                    visual = corroborate(task, facts, trace["observations"], job)
                    if visual is not None:
                        candidate = evaluate(task, visual, versions, trace["trace_id"])
                        if candidate.prediction["label"] in ("pass","reject"):
                            report, facts = candidate, visual
                            trace["b001_visual_review"] = True
                trace["facts"] = facts
                diagnostic = asdict(report)
                row = diagnostic.pop("prediction")
                trace["diagnostic"] = diagnostic
            row["latency_ms"] = (perf_counter() - started) * 1000
            validate_semantics("output", row, task=task, expected_artifact_version=versions[key])
        except BuildError:
            raise
        except Exception as exc:
            if selected is not None and not isinstance(exc, ExtractionFailure):
                trace.update(failure="annotation_executor_failed", failure_type=type(exc).__name__)
                continue
            if not isinstance(exc, ExtractionFailure):
                trace["failure_type"] = type(exc).__name__
                source = task["materials"][0] if task["materials"] else {"material_id": None, "page_index": None}
                exc = ExtractionFailure("unit_execution_failed", source)
            trace.update(failure=exc.code, failure_source=exc.source)
            row = {key: task[key] for key in ("audit_unit_id", "rule_id", "rule_version")}
            row.update(execution_status="error", label=None, applicability=None, evidence=[],
                       reason_code="execution_error", reason=exc.code, error_code=exc.code,
                       artifact_version=versions[key], trace_id=trace["trace_id"], cost_units=None)
            row["latency_ms"] = (perf_counter() - started) * 1000
            validate_semantics("output", row, task=task, expected_artifact_version=versions[key])
        trace["prediction"] = row
    return records


def write_result(policy, name, data):
    with authorize_output(policy, name) as token, create_output(token) as stream:
        stream.write(data)


def _resolve_build_context(root, receipt_path=None):
    """Verify against an explicit pinned receipt if matching, else derive sealed config & hash from root."""
    from tempfile import TemporaryDirectory
    from . import official
    selected = receipt_path or os.environ.get("RULEPILOT_BUILD_RECEIPT")
    public = official.sources()
    tool = official.hash_tool(public[official.HASH_PATH])
    if selected:
        rpath = safe_path(selected)
        if rpath.is_file():
            receipt = loads(read_bytes(rpath))
            if isinstance(receipt, dict) and receipt.get("status") == "complete":
                root_digest = tool.path_digest(root)
                if receipt.get("root_sha256") == root_digest and rpath.with_name("config.json").is_file():
                    return rpath, rpath.with_name("config.json"), root_digest, None
                if receipt_path is not None:
                    raise BuildError("invalid_build_receipt")
    # Standard organizer CLI mode: derive root digest and sealed config directly from the frozen build dir.
    manifest = loads(read_bytes(root / "artifact_manifest.json"))
    root_digest = tool.path_digest(root)
    merged_cfg = {}
    b001_review = []
    vision_rules = []
    vision_model = None
    overrides = {}
    for entry in manifest.get("entries", []):
        rule, ver = entry["rule_id"], entry["rule_version"]
        cfg_path = root / entry["path"] / "policy/config.json"
        if not cfg_path.is_file():
            continue
        rc = loads(read_bytes(cfg_path))
        if rc.get("build_label"):
            merged_cfg["build_label"] = rc["build_label"]
        if rc.get("pricing_version"):
            merged_cfg["pricing_version"] = rc["pricing_version"]
        if rule == "B001" and rc.get("review_evidence"):
            b001_review.append(ver)
        if rc.get("vision_model"):
            vision_model = rc["vision_model"]
            if rule not in vision_rules:
                vision_rules.append(rule)
        if rc.get("rule_param_overrides"):
            overrides[ARTIFACT_KEYS[rule, ver]] = rc["rule_param_overrides"]
    if b001_review:
        merged_cfg["b001_review_versions"] = sorted(set(b001_review))
    if vision_model:
        merged_cfg["vision_model"] = vision_model
        if vision_rules:
            merged_cfg["vision_rules"] = sorted(vision_rules)
    if overrides:
        merged_cfg["rule_param_overrides"] = overrides
    if (root / "iteration_report.json").is_file():
        merged_cfg["iteration_report"] = loads(read_bytes(root / "iteration_report.json"))
    tmp = TemporaryDirectory(prefix="rp-cfg-")
    cfg_file = Path(tmp.name) / "config.json"
    cfg_file.write_bytes(dumps(merged_cfg))
    return None, cfg_file, root_digest, tmp


def verified_batch(input_file, artifacts, out, targets_file=None, *, receipt_path=None, qwen_cache=None, qwen_live=False, qwen_local_port=None, package_replay=None):
    from .build import run_verified_build
    source = safe_path(input_file)
    root = safe_path(artifacts)
    output = Path(os.path.abspath(out))
    target = safe_path(output.parent)
    resolved_receipt, cfg_file, expected_root_sha, tmp_cfg = _resolve_build_context(root, receipt_path)
    try:
        # Use disjoint host-controlled directories. Never publish in inputs, trust or artifacts.
        protected = (source.parent, root, official_root())
        if resolved_receipt is not None:
            protected += (resolved_receipt.parent,)
        targets_path = safe_path(targets_file) if targets_file is not None else None
        if targets_path is not None:
            protected += (targets_path.parent,)
        if any(target.is_relative_to(p) or p.is_relative_to(target) for p in protected):
            raise BuildError("output_root_not_independent")
        if resolved_receipt is not None and any(resolved_receipt.is_relative_to(p) for p in (source.parent, root) + ((targets_path.parent,) if targets_path else ())):
            raise BuildError("external_receipt_required")
        data = read_bytes(source)
        tasks = tasks_from(data)
        job = dict(input=str(source), input_sha256=sha(data), output_root=str(target))
        if package_replay:
            from .b001_model_fields import verified_receipt
            folder, receipt_file, digest, mode = package_replay
            folder, receipt_file = safe_path(folder), safe_path(receipt_file)
            if (mode not in {"all", "demand"} or not folder.is_dir()
                    or any(folder.is_relative_to(p) or p.is_relative_to(folder) for p in (*protected, target))
                    or any(receipt_file.is_relative_to(p) for p in (source.parent, root, target))):
                raise BuildError("invalid_model_replay_root")
            job["package_replay"] = dict(answers=str(folder), mode=mode, receipt=verified_receipt(receipt_file, digest, sha(data)))
        if qwen_cache:
            cache = safe_path(qwen_cache)
            if not cache.is_dir() or any(cache.is_relative_to(p) or p.is_relative_to(cache) for p in (*protected, target)):
                raise BuildError("invalid_vision_cache_root")
            job["qwen_cache"] = str(cache)
        job["qwen_live"] = qwen_live
        if qwen_local_port is not None:
            job["qwen_local_port"] = qwen_local_port
        targets = None
        if targets_path:
            from .annotate import targets_from
            target_bytes = read_bytes(targets_path)
            targets = targets_from(target_bytes)
            job.update(targets=str(targets_path), targets_sha256=sha(target_bytes))
            units = {t["audit_unit_id"] for t in targets}
            tasks = [task for task in tasks if task["audit_unit_id"] in units]
        loaded, result = run_verified_build(root, config=cfg_file,
                                            expected_root_sha256=expected_root_sha, job=job)
    finally:
        if tmp_cfg is not None:
            tmp_cfg.cleanup()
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
                      loaded_modules=result["loaded_modules"], records=records, model_calls=result.get("model_calls", []))
    if targets is not None:
        trace_data["targets_sha256"] = job["targets_sha256"]
    return source, target, output, tasks, targets, rows, trace_data


def infer(input_file, artifacts, out, *, qwen_cache=None, qwen_live=False, qwen_local_port=None, package_replay=None):
    started = perf_counter()
    source, target, output, tasks, _, rows, trace = verified_batch(input_file, artifacts, out, qwen_cache=qwen_cache, qwen_live=qwen_live, qwen_local_port=qwen_local_port, package_replay=package_replay)
    from .rule_params import PRICING_TABLE_VERSION
    trace["resources"] = dict(scope="verified_batch", elapsed_ms=(perf_counter()-started)*1000,
                              scheduled_units=len(tasks), model_calls=len(trace["model_calls"]),
                              cache_replay_observations=sum(o.get("vision", {}).get("mode")=="replay"
                                  for record in trace["records"] for o in record["observations"]),
                              pricing_table_version=PRICING_TABLE_VERSION,
                              cost_usd=None)
    records = {r["audit_unit_id"]: r for r in trace["records"]}
    for record in records.values():
        record["model_call_count"] = 0
        record["model_call_keys"] = []
    for event in trace["model_calls"]:
        records[event["consumers"][0]["audit_unit_id"]]["model_call_count"] += 1
        for unit in {item["audit_unit_id"] for item in event["consumers"]}:
            records[unit]["model_call_keys"].append(event["cache_key"])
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
