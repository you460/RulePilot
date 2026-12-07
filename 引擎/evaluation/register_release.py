"""Evaluate a local baseline/candidate pair and register only aggregate gate evidence.

Run with a JSON manifest containing baseline_receipt, candidate_receipt and two
objects named repair and protection. Each has inputs, references and, for both
baseline and candidate, an object with outputs and trace paths. Paths may be
absolute or relative to the manifest. Only use development data.
"""
import argparse
import json
from hashlib import sha256
from pathlib import Path
import sys

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "backend"))
from app import product_releases
from app.cli import runtime
from app.protocol.io import loads
from comparisons.prepare import evaluate


def ids(rows):
    keys = [r["audit_unit_id"] for r in rows]
    if not keys or len(keys) != len(set(keys)):
        raise ValueError("评估单元缺失或重复")
    return set(keys)


def material_hashes(input_file, tasks):
    root = input_file.parent
    members, digests = {}, {}
    for task in tasks:
        for material in task["materials"]:
            target = (root / material["relative_path"]).resolve()
            if not target.is_relative_to(root):
                raise ValueError("材料路径超出本组输入")
            if target not in digests:
                digests[target] = sha256(runtime.read_bytes(target)).hexdigest()
            members[(task["audit_unit_id"], material["material_id"], material["page_index"])] = digests[target]
    return members


def measure(directory, split, releases):
    def path(name):
        return (directory / name).resolve()

    def read_lines(name):
        return [loads(line) for line in path(name).read_bytes().splitlines() if line.strip()]

    tasks, refs = (read_lines(split[k]) for k in ("inputs", "references"))
    units = ids(tasks)
    if units != ids(refs):
        raise ValueError("真值与输入范围不符")
    input_hash = sha256(path(split["inputs"]).read_bytes()).hexdigest()
    materials = material_hashes(path(split["inputs"]), tasks)
    results = {}
    hashes = {"inputs": input_hash, "references": sha256(path(split["references"]).read_bytes()).hexdigest()}
    hashes["materials"] = sha256(json.dumps(sorted(materials.items())).encode()).hexdigest()
    for side, entry in releases.items():
        files = split[side]
        trace = loads(path(files["trace"]).read_bytes())
        outputs = read_lines(files["outputs"])
        if (trace["input_sha256"] != input_hash or trace["root_sha256"] != entry["root"]
                or trace["artifact_versions"] != entry["versions"] or ids(trace["records"]) != units):
            raise ValueError("运行轨迹与评估输入或收据不符")
        lookup = {r["audit_unit_id"]: r["trace_id"] for r in trace["records"]}
        for record in trace["records"]:
            for obs in record["observations"]:
                mat = obs["material"]
                if materials[record["audit_unit_id"], mat["material_id"], mat["page_index"]] != obs["sha256"]:
                    raise ValueError("运行所读取的材料字节与评估输入不符")
        if any(r.get("audit_unit_id") not in lookup or lookup[r["audit_unit_id"]] != r.get("trace_id") for r in outputs):
            raise ValueError("审核输出与运行轨迹不符")
        versions = {"@".join(runtime.RULE_PAIRS[k]): v for k,v in entry["versions"].items()}
        results[side] = evaluate(tasks, outputs, refs, artifact_versions=versions)
        hashes[side] = {k:sha256(path(files[k]).read_bytes()).hexdigest() for k in ("outputs","trace")}
    a, b = results["baseline"], results["candidate"]
    if set(a) != units or set(b) != units:
        raise ValueError("评分器未返回全部预定单元")
    return units, {"all": len(units), "baseline_correct": sum(a[k]["joint_correct"] for k in units),
                   "candidate_correct": sum(b[k]["joint_correct"] for k in units),
                   "new_wrong": sum(a[k]["joint_correct"] and not b[k]["joint_correct"] for k in units),
                   "new_execution_failure": sum(b[k]["outcome"] in ("error","missing","invalid")
                       and b[k]["outcome"] != a[k]["outcome"] for k in units),
                   "incomplete": sum(r["outcome"] in ("missing","invalid") for d in (a,b) for r in d.values()),
                   "files": hashes}


def register_file(manifest):
    spec = loads(manifest.read_bytes())
    folder = manifest.parent
    releases = {k: product_releases.read_receipt(folder / spec[k+"_receipt"]) for k in ("baseline","candidate")}
    repair_ids, repair = measure(folder, spec["repair"], releases)
    protected_ids, protection = measure(folder, spec["protection"], releases)
    report = loads((Path(releases["candidate"]["path"]) / "iteration_report.json").read_bytes())
    if repair_ids & protected_ids or report["repair_sha256"] != repair["files"]["inputs"]:
        raise ValueError("反馈与保护划分重叠，或反馈输入与迭代报告不一致")
    eligible = (repair["candidate_correct"] >= repair["baseline_correct"] and protection["new_wrong"] == 0
                and all(s["incomplete"] == s["new_execution_failure"] == 0 for s in (repair, protection)))
    gate = dict(scope="local_development", eligible=eligible, repair=repair, protection=protection,
                baseline=releases["baseline"]["root"], candidate=releases["candidate"]["root"])
    return product_releases.register(**releases, gate=gate)


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("manifest", type=Path)
    print(json.dumps({"release_id":register_file(parser.parse_args().manifest.resolve())}))

