"""Official build, infer, annotate and evaluate commands, plus local build verification."""
import argparse
from dataclasses import asdict
import json
import sys


def main(argv=None):
    parser = argparse.ArgumentParser(prog="rulepilot")
    subs = parser.add_subparsers(dest="command", required=True)
    b = subs.add_parser("build")
    b.add_argument("--rules", required=True)
    b.add_argument("--config", required=True)
    b.add_argument("--out", required=True)
    load = subs.add_parser("load", help="verify a build using an external root receipt")
    for option in ("--artifacts", "--config", "--root-sha256", "--rule-id", "--rule-version"):
        load.add_argument(option, required=True)
    inference = subs.add_parser("infer")
    for option in ("--input", "--artifacts", "--out"):
        inference.add_argument(option, required=True)
    annotation = subs.add_parser("annotate")
    for option in ("--input", "--targets", "--artifacts", "--out"):
        annotation.add_argument(option, required=True)
    evaluation = subs.add_parser("evaluate", allow_abbrev=False)
    for option in ("--plugin", "--inputs", "--outputs", "--references", "--out"):
        evaluation.add_argument(option, required=True)
    iterate = subs.add_parser("iterate")
    for option in ("--base", "--feedback", "--input", "--out"):
        iterate.add_argument(option, required=True)
    args, unknown = parser.parse_known_args(argv)
    if unknown:
        parser.error("unrecognized arguments: " + " ".join(unknown))
    if args.command == "evaluate":
        from app.evaluation import run, EvaluationError
        try:
            result = run(args.plugin, args.inputs, args.outputs, args.references, args.out)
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
            from .annotate import annotate
            result = annotate(args.input, args.targets, args.artifacts, args.out)
            print(json.dumps(result, ensure_ascii=True))
            return 1 if result["errors"] else 0
        if args.command == "infer":
            from .infer import infer
            result = infer(args.input, args.artifacts, args.out)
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
        result = build(args.rules, args.config, args.out)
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
