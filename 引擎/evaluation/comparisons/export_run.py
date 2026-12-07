"""Export one scored run for local version comparison in the workbench."""
import argparse
from collections import defaultdict
import hashlib
import json
from pathlib import Path

if __package__:
    from .prepare import evaluate
else:
    from prepare import evaluate


def read_rows(path):
    raw = path.read_bytes()
    if raw.lstrip().startswith(b"["):
        return json.loads(raw)
    return [json.loads(line) for line in raw.splitlines() if line.strip()]


def export_run(inputs, references, outputs, trace, receipt):
    tasks, refs, predictions = (read_rows(p) for p in (inputs, references, outputs))
    tr, build = (json.loads(p.read_bytes()) for p in (trace, receipt))
    input_hash = hashlib.sha256(inputs.read_bytes()).hexdigest()
    if (tr["input_sha256"] != input_hash or build.get("status") != "complete"
            or tr["root_sha256"] != build["root_sha256"] or tr["artifact_versions"] != dict(build["artifact_versions"])):
        raise ValueError("输入、运行轨迹与构建收据不一致")
    ids = {t["audit_unit_id"]: (t["rule_id"], t["rule_version"]) for t in tasks}
    labels = {g["audit_unit_id"]: (g["rule_id"], g["rule_version"], g["label"], g["applicability"]) for g in refs}
    if not ids or len(ids) != len(tasks) or len(labels) != len(refs) or ids.keys() != labels.keys():
        raise ValueError("输入和评估答案的审核单元缺失或重复")
    if any(labels[uid][:2] != pair for uid, pair in ids.items()):
        raise ValueError("评估答案与任务的规则版本不一致")
    trace_rows = {row["audit_unit_id"]: row["trace_id"] for row in tr["records"]}
    if len(trace_rows) != len(tr["records"]) or not trace_rows.keys() <= ids.keys():
        raise ValueError("运行轨迹包含错误或重复的审核单元")
    versions = {}
    for rule, version in set(ids.values()):
        key = version if rule == "B001" else rule + "/" + version
        versions[rule + "@" + version] = tr["artifact_versions"][key]
    diagnostics = evaluate(tasks, predictions, refs, artifact_versions=versions)
    grouped = defaultdict(list)
    for row in predictions:
        uid = row.get("audit_unit_id")
        if not isinstance(uid, str) or not uid:
            raise ValueError("预测中有无法定位的审核单元")
        if uid in ids and trace_rows.get(uid) != row.get("trace_id"):
            raise ValueError("预测记录与所选轨迹的 trace_id 不一致")
        grouped[uid].append({key: row.get(key) for key in ("rule_id","rule_version","artifact_version","label","applicability")})
    units = []
    for uid in sorted(set(ids) | set(grouped)):
        diag = diagnostics.get(uid)
        outcome = diag["outcome"] if diag else "outside_scope"
        units.append(dict(id=uid, outcome=outcome, correct=bool(diag and diag["joint_correct"]),
                          issues=(diag["issues"] or [outcome]) if diag and outcome not in ("pass","reject","ambiguous") else [],
                          records=grouped[uid]))
    scope = json.dumps(labels, ensure_ascii=False, sort_keys=True, separators=(",",":")).encode()
    return dict(format="rulepilot-comparison-run-v1", input_sha256=input_hash,
                assessment_sha256=hashlib.sha256(scope).hexdigest(), root=tr["root_sha256"],
                versions=versions, units=units)


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    for name in ("inputs","references","outputs","trace","receipt","out"):
        parser.add_argument("--"+name, type=Path, required=True)
    args = parser.parse_args()
    report = export_run(args.inputs,args.references,args.outputs,args.trace,args.receipt)
    with args.out.open("x",encoding="utf8") as stream:
        json.dump(report,stream,ensure_ascii=False)
