"""Official build arguments. Other commands explicitly fail until separately implemented."""
import argparse
from dataclasses import asdict
import json
import sys
from .build import build, load_build
from .runtime import BuildError
from app.protocol.errors import ProtocolError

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
    for name in ("infer", "annotate", "iterate", "evaluate"):
        p = subs.add_parser(name)
        p.add_argument("remaining", nargs=argparse.REMAINDER)
    args, unknown = parser.parse_known_args(argv)
    if args.command not in ("build", "load"):
        print(json.dumps({"error": "not_implemented_in_cli1", "command": args.command}), file=sys.stderr)
        return 2
    if unknown:
        parser.error("unrecognized arguments: " + " ".join(unknown))
    try:
        if args.command == "load":
            result = load_build(args.artifacts, config=args.config, expected_root_sha256=args.root_sha256,
                                rule_id=args.rule_id, version=args.rule_version)
            print(json.dumps({"status": "verified", "rule_id": args.rule_id, "rule_version": args.rule_version,
                              "executor_id": result.executor_id(args.rule_version),
                              "artifact_version": dict(result.artifact_versions)[args.rule_version],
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
