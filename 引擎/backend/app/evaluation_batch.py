"""Local sequential evaluation batches; the official single-plugin CLI stays independent."""
import argparse
from collections import Counter
import json
from pathlib import Path
import sys
from uuid import uuid4

from app import evaluation


def run_batch(plugins, inputs, outputs, references, out_dir, *, disabled=()):
    root = Path(out_dir).resolve()
    lock = evaluation.EVALUATION.parent / "docs/a1-official-files.json"
    official = Path(json.loads(lock.read_bytes())["official_root"]).resolve()
    if root.is_relative_to(official) or root.is_relative_to(evaluation.EVALUATION.resolve()):
        raise ValueError("protected_batch_destination")
    batch_id = str(uuid4())
    folder = root / batch_id
    folder.mkdir(parents=True, exist_ok=False)
    index = {"batch_id":batch_id, "selected":list(plugins), "status":"running", "results":[]}
    index_path = folder / "batch.json"
    evaluation._publish(index_path, index)
    for ordinal, plugin in enumerate(index["selected"], start=1):
        # Only the ordinal enters the path; plugin IDs are registry keys.
        report = folder / f"{ordinal:03d}.json"
        try:
            result = evaluation.run(plugin, inputs, outputs, references, report, enabled=plugin not in disabled)
            result["report"] = report.name
            if result["errors"] == [{"code":"plugin_disabled"}] and result["worker_pid"] is None:
                result["status"] = "disabled"
        except (OSError, ValueError, KeyError, TypeError) as exc:
            code = str(exc) if isinstance(exc, evaluation.EvaluationError) else "evaluation_io_or_config_error"
            result = {"plugin_id":plugin, "status":"error", "report":None,
                      "errors":[{"code":code, "detail":str(exc)}]}
        index["results"].append(result)
        evaluation._publish(index_path, index)
    counts = Counter(r["status"] for r in index["results"])
    index["counts"] = {key:counts[key] for key in ("complete","error","disabled")}
    index["status"] = "finished_with_errors" if counts["error"] else "complete"
    evaluation._publish(index_path, index)
    return index_path, index


def main(argv=None):
    parser = argparse.ArgumentParser(description="Run registered local evaluation plugins in order.")
    parser.add_argument("--plugins", nargs="+", required=True)
    for name in ("--inputs","--outputs","--references","--out-dir"):
        parser.add_argument(name, required=True)
    args = parser.parse_args(argv)
    try:
        path,index = run_batch(args.plugins, args.inputs, args.outputs, args.references, args.out_dir)
    except (OSError, ValueError, KeyError) as exc:
        print(json.dumps({"error":"batch_io_or_config_error","detail":str(exc)}),file=sys.stderr)
        return 1
    print(json.dumps({"batch_id":index["batch_id"],"index":str(path),"status":index["status"],
                      "counts":index["counts"]}))
    return int(bool(index["counts"]["error"]))


if __name__ == "__main__":
    raise SystemExit(main())
