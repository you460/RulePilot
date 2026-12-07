"""Offline preparation of the two registered synthetic views. Run from the evaluation side."""
from collections import defaultdict
from copy import deepcopy
import json
from pathlib import Path
import subprocess
import sys

HERE = Path(__file__).resolve().parent
WORKER = HERE.parent / "conclusion/worker.py"
SOURCE = HERE.parents[1] / "runtime/eval-conclusion-01/accept-01/comparison"
VALID = {"pass", "reject", "ambiguous"}


def read_lines(name):
    return [json.loads(line) for line in (SOURCE/name).read_bytes().splitlines()]


def evaluate(tasks, predictions, truth, **extra):
    context = dict(schema_version="1.3.1", purpose="synthetic_comparison", **extra)
    payload = dict(inputs=tasks, outputs=predictions, references=truth, context=context)
    result = subprocess.run([sys.executable, "-I", "-B", str(WORKER)],
                            input=json.dumps(payload).encode(), capture_output=True, check=True)
    report = json.loads(result.stdout)
    if report["errors"]:
        raise ValueError(report["errors"])
    return {row["audit_unit_id"]:row for row in report["diagnostics"] if "audit_unit_id" in row}


def index(rows):
    result = defaultdict(list)
    for row in rows:
        result[row["audit_unit_id"]].append(row)
    return result


def describe(records):
    return [{k:r[k] for k in ("rule_id","rule_version","artifact_version","label","applicability")} for r in records]


def project(tasks, truth, old, new, baseline_versions, candidate_versions):
    left = evaluate(tasks, old, truth, artifact_versions=baseline_versions)
    right = evaluate(tasks, new, truth, artifact_versions=candidate_versions,
                     baseline_outputs=old, baseline_artifact_versions=baseline_versions)
    before, after = index(old), index(new)
    rows = []
    for uid in sorted(set(left) | before.keys() | after.keys()):
        issues = []
        if uid not in left:
            issues.append("outside_scope")
        else:
            for side, diag in (("baseline",left[uid]), ("candidate",right[uid])):
                if diag["outcome"] not in VALID:
                    issues.extend(side+"/"+s for s in (diag["issues"] or [diag["outcome"]]))
        row = dict(id=uid,baseline=describe(before[uid]),candidate=describe(after[uid]),issues=issues)
        if issues:
            row.update(group=right[uid]["change"] if uid in left else "excluded",decision_changed=None)
        else:
            a,b=before[uid][0],after[uid][0]
            row.update(group=right[uid]["change"],
                       decision_changed=(a["label"],a["applicability"])!=(b["label"],b["applicability"]))
        rows.append(row)
    return dict(scope_count=len(tasks),baseline_versions=baseline_versions,candidate_versions=candidate_versions,rows=rows)


def build_views():
    tasks,truth,new = map(read_lines, ("inputs.jsonl","references.jsonl","outputs.jsonl"))
    old = json.loads((SOURCE/"context.json").read_bytes())["baseline_outputs"]
    baseline_versions = {}
    candidate_versions = {}
    for group,versions,release in ((old,baseline_versions,"base"),(new,candidate_versions,"next")):
        for row in group:
            key=row["rule_id"]+"@"+row["rule_version"]
            row["artifact_version"]=versions[key]="synthetic-"+release+"-"+row["rule_version"]
    # Both labels on this synthetic unit are incorrect. Exercise decision-only change.
    new[3]["label"]="ambiguous"
    normal=project(tasks,truth,old,new,baseline_versions,candidate_versions)
    prior=json.loads((SOURCE/"report.json").read_bytes())
    assert {r["id"]:r["group"] for r in normal["rows"]}=={
        r["audit_unit_id"]:r["change"] for r in prior["diagnostics"] if "audit_unit_id" in r}
    bad=deepcopy(new)
    bad[1]["artifact_version"]="synthetic-base-1.0"
    del bad[2]
    bad.append(dict(bad[-1]))
    bad.append(dict(bad[0],audit_unit_id="synthetic-extra"))
    return {"paired":normal, "incomplete":project(tasks,truth,old,bad,baseline_versions,candidate_versions)}


if __name__=="__main__":
    (HERE/"views.json").write_text(json.dumps(build_views(),ensure_ascii=False,indent=2)+"\n",encoding="utf8")
