"""Local evaluation dispatcher. Imported only for the evaluate command."""
import hashlib
import json
import math
import os
from pathlib import Path
import subprocess
import sys
import tempfile

from app.protocol.official import contracts

EVALUATION = Path(__file__).resolve().parents[2] / "evaluation"
REGISTRY = EVALUATION / "registry.json"
WORKER = EVALUATION / "conclusion/worker.py"
IDENTITY = ("plugin_id", "plugin_version", "input_schema_version")
RATES = ("accuracy", "machine_review_rate", "machine_accuracy", "applicability_accuracy",
         "label_only_accuracy", "quality")


class EvaluationError(ValueError):
    """Dispatcher failure before a plugin report is available."""


def _resolve(plugin):
    registry = json.loads(REGISTRY.read_bytes())
    if plugin in registry:
        cfg = registry[plugin]
        directory = (REGISTRY.parent / cfg["directory"]).resolve()
        if not directory.is_relative_to(REGISTRY.parent.resolve()):
            raise EvaluationError("invalid_plugin_directory")
        m = json.loads((directory / "manifest.json").read_bytes())
        if (m["plugin_id"] != plugin or m["input_schema_version"] != "1.3.1"
                or not isinstance(m["plugin_version"], str) or not m["plugin_version"].strip()
                or type(cfg["enabled"]) is not bool or type(cfg["timeout_seconds"]) not in (int, float)
                or not math.isfinite(cfg["timeout_seconds"]) or cfg["timeout_seconds"] <= 0):
            raise EvaluationError("invalid_plugin_registration")
        return {k:m[k] for k in IDENTITY}, directory, cfg
    if ":" in plugin and plugin.count(":") == 1:
        timeout = float(os.environ.get("PLUGIN_TIMEOUT_SECONDS", "30"))
        if not math.isfinite(timeout) or timeout <= 0:
            timeout = 30.0
        identity = {"plugin_id": plugin, "plugin_version": "dynamic", "input_schema_version": "1.3.1"}
        return identity, EVALUATION, {"enabled": True, "timeout_seconds": timeout, "dynamic_entrypoint": plugin}
    raise EvaluationError("plugin_not_registered")


def _failure(identity, code, detail=None):
    error = {"code":code}
    if detail:
        error["detail"] = detail
    return {**identity, "metrics":{}, "diagnostics":[], "errors":[error]}


def _validate(data, identity, strict_loads):
    result = strict_loads(data.decode("utf-8"))
    if (not isinstance(result, dict) or set(result) != {*IDENTITY, "metrics", "errors", "diagnostics"}
            or any(result[k] != v for k,v in identity.items())
            or not isinstance(result["metrics"], dict) or not isinstance(result["errors"], list)
            or not isinstance(result["diagnostics"], list)):
        raise ValueError("invalid report fields or identity")
    json.dumps(result, allow_nan=False)
    if result["errors"] and result["metrics"]:
        raise ValueError("failed report contains metrics")
    if identity["plugin_id"] == "quality" and not result["errors"]:
        for key in RATES:
            value = result["metrics"][key]
            if value is not None and (type(value) not in (int,float) or not 0 <= value <= 1):
                raise ValueError("invalid rate: " + key)
    return result


def _publish(out, report):
    data = json.dumps(report, ensure_ascii=False, allow_nan=False, indent=2).encode("utf-8") + b"\n"
    out.parent.mkdir(parents=True, exist_ok=True)
    path = None
    try:
        with tempfile.NamedTemporaryFile(dir=out.parent, delete=False) as tmp:
            path = Path(tmp.name)
            tmp.write(data)
        os.replace(path, out)
    finally:
        if path is not None:
            path.unlink(missing_ok=True)
    return hashlib.sha256(data).hexdigest()


def receipt_versions(raw, expected_sha256, reader):
    from app.cli.runtime import RULE_PAIRS

    if hashlib.sha256(raw).hexdigest() != expected_sha256:
        raise ValueError("artifact_receipt_digest_mismatch")
    receipt = reader.strict_loads(raw.decode("utf-8"))
    if not isinstance(receipt, dict) or receipt.get("status") != "complete" or not isinstance(receipt.get("artifact_versions"), list):
        raise ValueError("invalid_build_receipt")
    versions = {}
    for row in receipt["artifact_versions"]:
        if not isinstance(row, list) or len(row) != 2 or not all(isinstance(v, str) and v.strip() for v in row):
            raise ValueError("invalid_receipt_version")
        key, version = row
        if key not in RULE_PAIRS:
            raise ValueError("unknown_receipt_rule")
        binding = "@".join(RULE_PAIRS[key])
        if binding in versions:
            raise ValueError("duplicate_receipt_rule")
        versions[binding] = version
    if not versions:
        raise ValueError("empty_artifact_receipt")
    return versions


def run(plugin, inputs, outputs, references, out, *, enabled=True, baseline_outputs=None,
        artifact_receipt=None, baseline_artifact_receipt=None):
    identity, directory, cfg = _resolve(plugin)
    paths = dict(inputs=Path(inputs), outputs=Path(outputs), references=Path(references))
    if baseline_outputs is not None:
        if plugin != "quality":
            raise EvaluationError("baseline_requires_quality_plugin")
        paths["baseline_outputs"] = Path(baseline_outputs)
    receipts = {}
    if artifact_receipt or baseline_artifact_receipt:
        if plugin != "quality":
            raise EvaluationError("artifact_receipt_requires_quality_plugin")
        if not artifact_receipt or bool(baseline_outputs) != bool(baseline_artifact_receipt):
            raise EvaluationError("supply_a_verified_receipt_for_each_compared_output")
        receipts["artifact_versions"] = artifact_receipt
        if baseline_artifact_receipt:
            receipts["baseline_artifact_versions"] = baseline_artifact_receipt
        paths.update({key: Path(spec[0]) for key, spec in receipts.items()})
    out = Path(out)
    raw_official = json.loads((EVALUATION.parent / "docs/a1-official-files.json").read_bytes())["official_root"]
    if raw_official == "__SET_BY_SETUP_PROJECT__" and os.environ.get("RULEPILOT_OFFICIAL_ROOT"):
        raw_official = os.environ["RULEPILOT_OFFICIAL_ROOT"]
    official_root = Path(raw_official)
    if out.resolve().is_relative_to(official_root.resolve()):
        raise EvaluationError("official_output_forbidden")
    if out.resolve() == REGISTRY.resolve() or out.resolve().is_relative_to(directory.resolve()):
        raise EvaluationError("report_overlaps_plugin_registration")
    if any(out.resolve() == p.resolve() or (out.exists() and p.exists() and out.samefile(p))
           for p in paths.values()):
        raise EvaluationError("report_overlaps_evaluation_input")
    wants_pages = cfg.get("material_context") == "referenced_png"
    if wants_pages and out.exists() and out.suffix.lower() == ".png":
        raise EvaluationError("report_overlaps_image_namespace")
    pid = exit_code = None
    hashes = {}
    if not enabled or not cfg["enabled"]:
        report = _failure(identity, "plugin_disabled")
    else:
        reader = contracts()
        try:
            for key,p in paths.items():
                hashes[key] = hashlib.sha256(reader.regular_bytes(p)).hexdigest()
            args = {k:reader.read_rows(p, missing_ok=False) for k,p in paths.items() if k not in receipts}
            args["context"] = {"schema_version":identity["input_schema_version"], "purpose":"offline_evaluation"}
            for key, (_, expected_sha256) in receipts.items():
                raw = reader.regular_bytes(paths[key])
                args["context"][key] = receipt_versions(raw, expected_sha256, reader)
                hashes[key] = expected_sha256
            if baseline_outputs is not None:
                args["context"]["baseline_outputs"] = args.pop("baseline_outputs")
            if wants_pages:
                from app.evaluation_materials import referenced_pages
                args["context"]["material_pages"] = referenced_pages(
                    args["inputs"], args["outputs"], paths["inputs"],
                    {Path(os.path.abspath(p)) for p in paths.values()}, reader)
            payload = json.dumps(args, allow_nan=False).encode("utf-8")
        except (ValueError, OSError) as exc:
            report = _failure(identity, "invalid_evaluation_input", str(exc))
        else:
            try:
                worker_args = [sys.executable, "-I", "-B", str(WORKER), str(directory)]
                if "dynamic_entrypoint" in cfg:
                    worker_args.append(cfg["dynamic_entrypoint"])
                with subprocess.Popen(worker_args, cwd=directory,
                                      stdin=subprocess.PIPE, stdout=subprocess.PIPE, stderr=subprocess.PIPE) as process:
                    pid = process.pid
                    try:
                        raw, _ = process.communicate(payload, timeout=cfg["timeout_seconds"])
                    except subprocess.TimeoutExpired:
                        process.kill()
                        process.communicate()
                        raise
                    finally:
                        exit_code = process.returncode
                if exit_code:
                    code = {3:"plugin_invalid_output", 4:"plugin_mutated_input"}.get(exit_code, "plugin_failed")
                    report = _failure(identity, code, f"worker exit {exit_code}")
                else:
                    report = _validate(raw, identity, reader.strict_loads)
            except subprocess.TimeoutExpired:
                report = _failure(identity, "plugin_timeout")
            except OSError as exc:
                report = _failure(identity, "plugin_launch_failed", str(exc))
            except (ValueError, KeyError, TypeError, RecursionError) as exc:
                report = _failure(identity, "plugin_invalid_output", str(exc))
            try:
                if any(hashlib.sha256(reader.regular_bytes(p)).hexdigest() != hashes[k] for k,p in paths.items()):
                    report = _failure(identity, "evaluation_input_changed")
            except (OSError, ValueError):
                report = _failure(identity, "evaluation_input_changed")
    sha = _publish(out, report)
    return {"status":"error" if report["errors"] else "complete", **identity, "report":str(out),
            "report_sha256":sha, "input_sha256":hashes, "worker_pid":pid, "worker_exit":exit_code,
            "errors":report["errors"]}
