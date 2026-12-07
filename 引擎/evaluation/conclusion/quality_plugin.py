"""Conclusion quality adapter. The caller supplies the official 1.3.1 quality module."""
import json
from pathlib import Path

from quality import ContractError, metric

MANIFEST = json.loads(Path(__file__).with_name("manifest.json").read_bytes())
RATES = ("accuracy", "machine_review_rate", "machine_accuracy", "applicability_accuracy",
         "label_only_accuracy", "correct_decisive_coverage", "quality")
COUNTS = ("all", "correct", "label_only_correct", "applicability_correct", "binary_truth",
          "binary_correct", "pass", "reject", "ambiguous", "invalid", "error", "missing",
          "extraneous", "unidentified_invalid_records")


def version_map(context, name):
    versions = context.get(name)
    if name in context and (not isinstance(versions, dict) or
                            not all(isinstance(v, str) and v.strip() for v in versions.values())):
        raise ValueError(f"{name} must map rule_id@rule_version to artifact_version")
    return versions


def evaluate(inputs, outputs, references, context):
    report = {key: MANIFEST[key] for key in ("plugin_id", "plugin_version", "input_schema_version")}
    diagnostics = []
    report.update(metrics={}, diagnostics=diagnostics, errors=[])
    try:
        if (not isinstance(context, dict) or context.get("schema_version") != report["input_schema_version"]
                or not isinstance(context.get("purpose"), str) or not context["purpose"].strip()):
            raise ValueError("expected schema_version 1.3.1 and nonempty purpose")
        if not all(isinstance(x, list) for x in (inputs, outputs, references)):
            raise ValueError("inputs, outputs and references must be lists")
        result = metric(references, outputs, inputs, version_map(context, "artifact_versions"))
        correct = set(result["correct_ids"])
        previous = None
        if "baseline_outputs" in context:
            if not isinstance(context["baseline_outputs"], list):
                raise ValueError("baseline_outputs must be a list")
            baseline = metric(references, context["baseline_outputs"], inputs,
                              version_map(context, "baseline_artifact_versions"))
            previous = set(baseline["correct_ids"])
        predictions = {p["audit_unit_id"]: p for p in outputs
                       if isinstance(p, dict) and isinstance(p.get("audit_unit_id"), str)}
        for ref in references:
            uid = ref["audit_unit_id"]
            row = {"audit_unit_id": uid, "rule_id": ref["rule_id"], "rule_version": ref["rule_version"],
                   "outcome": result["outcomes"][uid], "joint_correct": uid in correct,
                   "issues": result["issues"].get(uid, [])}
            if row["outcome"] in ("pass", "reject", "ambiguous"):
                row["label_correct"] = row["outcome"] == ref["label"]
                row["applicability_correct"] = predictions[uid]["applicability"] == ref["applicability"]
            elif row["outcome"] == "error":
                row["error_code"] = predictions[uid]["error_code"]
            if previous is not None:
                if (uid in previous) == (uid in correct):
                    row["change"] = "unchanged"
                else:
                    row["change"] = "fixed" if uid in correct else "new_error"
            diagnostics.append(row)
        metrics = {key: result[key] for key in COUNTS + RATES}
        metrics["label_confusion_matrix"] = result["label_confusion_matrix"]
        if not result["all"]:
            diagnostics.append({"code": "empty_reference_set", "undefined": list(RATES)})
        elif result["machine_accuracy"] is None:
            diagnostics.append({"code": "no_machine_decisions", "undefined": ["machine_accuracy"]})
        if result["all"] and not result["binary_truth"]:
            diagnostics.append({"code": "no_binary_truth", "coverage_fallback": "accuracy"})
        for key in ("extraneous", "unidentified_invalid_records"):
            if result[key]:
                diagnostics.append({"code": key, "count": result[key]})
        report["metrics"] = metrics
    except (ContractError, ValueError, TypeError, KeyError) as exc:
        report["errors"].append({"code": "invalid_evaluation_data", "detail": str(exc)})
    return report
