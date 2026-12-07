"""Official build, infer, annotate and evaluate commands, plus local build verification."""
import argparse
from dataclasses import asdict
import json
import os
import sys


def main(argv=None):
    parser = argparse.ArgumentParser(prog="rulepilot")
    subs = parser.add_subparsers(dest="command", required=True)
    b = subs.add_parser("build")
    b.add_argument("--rules", required=True)
    b.add_argument("--config", required=True)
    b.add_argument("--out", required=True)
    b.add_argument("--base-artifacts", help="Optional baseline artifacts directory for change-impact and selective reuse reporting")
    load = subs.add_parser("load", help="verify a build using an external root receipt")
    for option in ("--artifacts", "--config", "--root-sha256", "--rule-id", "--rule-version"):
        load.add_argument(option, required=True)
    inference = subs.add_parser("infer")
    for option in ("--input", "--artifacts", "--out"):
        inference.add_argument(option, required=True)
    inference.add_argument("--qwen-cache", help="Trusted directory of saved Qwen responses")
    inference.add_argument("--qwen-local-port", type=int, help="Send uncached requests only to this loopback HTTP port")
    inference.add_argument("--qwen-live", action="store_true", help="Allow paid API calls for uncached images")
    for option in ("--answers", "--receipt", "--receipt-sha256"):
        inference.add_argument(option, help="Trusted offline B001 whole-order model batch (requires all three options)")
    inference.add_argument("--model-routing", choices=("demand", "all"), help="Use on-demand or exhaustive verified response replay")
    annotation = subs.add_parser("annotate")
    for option in ("--input", "--targets", "--artifacts", "--out"):
        annotation.add_argument(option, required=True)
    for option in ("--answers","--receipt","--receipt-sha256"):
        annotation.add_argument(option, help="Optional trusted offline B001 model batch; supply all three options")
    evaluation = subs.add_parser("evaluate", allow_abbrev=False)
    for option in ("--plugin", "--inputs", "--outputs", "--references", "--out"):
        evaluation.add_argument(option, required=True)
    evaluation.add_argument("--baseline-outputs", help="Compare quality outcomes with predictions from an earlier run")
    for option in ("--artifact-receipt", "--baseline-artifact-receipt"):
        evaluation.add_argument(option, nargs=2, metavar=("FILE", "SHA256"),
                                help="Verified build receipt and its independently trusted SHA256; "
                                     "omit both receipts to skip artifact identity checks")
    iterate = subs.add_parser("iterate")
    for option in ("--base", "--feedback", "--input", "--out"):
        iterate.add_argument(option, required=True)
    args, unknown = parser.parse_known_args(argv)
    if unknown:
        parser.error("unrecognized arguments: " + " ".join(unknown))
    if args.command == "evaluate":
        from app.evaluation import run, EvaluationError
        try:
            result = run(args.plugin, args.inputs, args.outputs, args.references, args.out,
                         baseline_outputs=args.baseline_outputs, artifact_receipt=args.artifact_receipt,
                         baseline_artifact_receipt=args.baseline_artifact_receipt)
        except (OSError, ValueError, KeyError, TypeError) as exc:
            code = str(exc) if isinstance(exc, EvaluationError) else "evaluation_io_or_config_error"
            print(json.dumps({"status":"error", "plugin_id":args.plugin, "error":code,
                              "detail":str(exc), "report_written":False}), file=sys.stderr)
            return 1
        print(json.dumps(result, ensure_ascii=True))
        return 1 if result["errors"] else 0
    from .build import build, load_build
    from .runtime import ARTIFACT_KEYS, BuildError
    from app.protocol.errors import ProtocolError
    try:
        if args.command == "iterate":
            from .iterate import iterate
            result = iterate(args.base, args.feedback, args.input, args.out)
            print(json.dumps(result, ensure_ascii=True))
            return 0
        if args.command == "annotate":
            receipt_args = (args.answers, args.receipt, args.receipt_sha256)
            if any(receipt_args):
                if not all(receipt_args):
                    raise BuildError("model_receipt_options_incomplete")
                from .model_annotate import annotate as replay_annotate
                result = replay_annotate(args, allow_local=True)
            else:
                from .annotate import annotate
                result = annotate(args.input, args.targets, args.artifacts, args.out)
            print(json.dumps(result, ensure_ascii=True))
            return 1 if result["errors"] else 0
        if args.command == "infer":
            from .infer import infer
            cache = args.qwen_cache or os.environ.get("RULEPILOT_QWEN_CACHE")
            live_flag = os.environ.get("RULEPILOT_QWEN_LIVE")
            live = (
                args.qwen_live
                or live_flag == "1"
                or (live_flag != "0" and args.qwen_local_port is None and bool(os.environ.get("OPENAI_API_KEY") or os.environ.get("DASHSCOPE_API_KEY")))
            )
            if args.qwen_local_port is not None:
                if live or not 1 <= args.qwen_local_port <= 65535:
                    raise BuildError("invalid_qwen_local_transport")
            options = (args.answers, args.receipt, args.receipt_sha256)
            replay = None
            if any(options) or args.model_routing:
                if not all(options):
                    raise BuildError("model_receipt_options_incomplete")
                replay = (*options, args.model_routing or "demand")
            result = infer(args.input, args.artifacts, args.out, qwen_cache=cache, qwen_live=live, qwen_local_port=args.qwen_local_port, package_replay=replay)
            print(json.dumps(result, ensure_ascii=True))
            return 1 if result["missing"] or result["errors"] else 0
        if args.command == "load":
            result = load_build(args.artifacts, config=args.config, expected_root_sha256=args.root_sha256,
                                rule_id=args.rule_id, version=args.rule_version)
            print(json.dumps({"status": "verified", "rule_id": args.rule_id, "rule_version": args.rule_version,
                              "executor_id": result.executor_id(args.rule_version, args.rule_id),
                              "artifact_version": dict(result.artifact_versions)[ARTIFACT_KEYS[args.rule_id, args.rule_version]],
                              "root_sha256": result.root_sha256}))
            return 0
        result = build(args.rules, args.config, args.out, base_artifacts=args.base_artifacts)
        print(json.dumps({"status": "complete", **asdict(result)}, ensure_ascii=True))
        return 0
    except Exception as exc:
        code = exc.code if isinstance(exc, BuildError) else "build_input_or_io_error"
        body = {"status": "error", "error": code}
        if isinstance(exc, BuildError):
            body["detail"] = exc.detail
        elif isinstance(exc, ProtocolError):
            body.update(stage=exc.stage, line=exc.line)
        print(json.dumps(body, ensure_ascii=False), file=sys.stderr)
        return 1

if __name__ == "__main__":
    raise SystemExit(main())
