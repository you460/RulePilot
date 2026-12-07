"""Report a verified infer batch's usage using an optional, versioned flat token tariff."""
import argparse
from collections import Counter
from decimal import Decimal
import hashlib
import json
import math
from pathlib import Path


def estimate(calls, tariff):
    if not calls:
        return "0"
    if not tariff:
        return None
    total = Decimal(0)
    for call in calls:
        model = tariff["models"].get(call.get("model"))
        usage = call.get("usage")
        if not model or not isinstance(usage, dict) or not call.get("request_id"):
            return None
        prompt = usage.get("prompt_tokens")
        completion = usage.get("completion_tokens")
        cached = (usage.get("prompt_tokens_details") or {}).get("cached_tokens", 0)
        if not all(type(v) is int and v >= 0 for v in (prompt, completion, cached)) or cached > prompt:
            return None
        if "total_tokens" in usage and usage["total_tokens"] != prompt + completion:
            return None
        for key, count in (("input",prompt-cached), ("output",completion), ("cached_input",cached)):
            if not count:
                continue
            if key not in model:
                return None
            rate = Decimal(str(model[key]))
            if not rate.is_finite() or rate < 0:
                raise ValueError("Invalid rate per million tokens")
            total += rate * count / 1_000_000
    return str(total)


def report(tasks_path, predictions_path, trace_path, tariff_path=None):
    trace = json.loads(trace_path.read_bytes())
    task_bytes = tasks_path.read_bytes()
    if hashlib.sha256(task_bytes).hexdigest() != trace["input_sha256"]:
        raise ValueError("Batch input differs from trace")
    tasks = [json.loads(line) for line in task_bytes.splitlines() if line.strip()]
    predictions = [json.loads(line) for line in predictions_path.read_bytes().splitlines() if line.strip()]
    scheduled = {row["audit_unit_id"] for row in tasks}
    records = {row["audit_unit_id"]:row["trace_id"] for row in trace["records"]}
    if len(scheduled) != len(tasks) or set(records) != scheduled or len(trace["records"]) != len(tasks):
        raise ValueError("Trace unit list differs from input")
    counted = {}
    for row in predictions:
        uid = row["audit_unit_id"]
        if uid in counted or records.get(uid) != row["trace_id"] or uid not in scheduled:
            raise ValueError("Prediction does not uniquely match a trace record")
        counted[uid] = row["execution_status"]
    outcomes = Counter(counted.values())
    outcomes["missing"] = len(tasks) - len(counted)
    calls = trace["model_calls"]
    resources = trace["resources"]
    elapsed = resources["elapsed_ms"]
    if not math.isfinite(elapsed) or elapsed < 0 or resources["scheduled_units"] != len(tasks) or len(calls) != resources["model_calls"]:
        raise ValueError("Inconsistent counters")
    tariff = None
    price_hash = None
    if tariff_path:
        data = tariff_path.read_bytes()
        price_hash = hashlib.sha256(data).hexdigest()
        tariff = json.loads(data)
        if not all(isinstance(tariff.get(k),str) and tariff[k].strip() for k in ("version","currency","source")) or not isinstance(tariff.get("models"),dict):
            raise ValueError("Tariff requires version, currency, source and model rates per million tokens")
    return dict(all=len(tasks),outcomes=dict(outcomes),elapsed_ms=elapsed,live_attempts=len(calls),
                cache_replay_observations=resources["cache_replay_observations"],provider_cost=estimate(calls,tariff),
                currency=tariff["currency"] if tariff else None,tariff_version=tariff["version"] if tariff else None,
                tariff_sha256=price_hash, input_sha256=trace["input_sha256"],root_sha256=trace["root_sha256"])


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    for key in ("tasks","predictions","trace","out"):
        parser.add_argument("--"+key,required=True,type=Path)
    parser.add_argument("--tariff",type=Path)
    args = parser.parse_args()
    result = report(args.tasks,args.predictions,args.trace,args.tariff)
    with args.out.open("x",encoding="utf8") as stream:
        json.dump(result,stream,ensure_ascii=False,indent=2)
