"""Create a local 62-entry RulePilot delivery from a Git commit and explicit inputs."""
import argparse
import csv
import hashlib
import json
import os
from pathlib import Path
import re
import shutil
import subprocess
import sys
import zipfile

BASE = "01_规则包/基础规则版本.jsonl"
ADVANCED = "01_规则包/进阶规则60条.jsonl"
HASH_TOOL = "02_协议与评分/校验工具/artifact_hash.py"
LOCK = "docs/a1-official-files.json"
INVENTORY = "scripts/offline-bootstrap/inventory.json"
REQUIRED = {("B001", "3.0"), ("B001", "3.1")} | {(f"R{i:03d}", "3.0") for i in range(1, 61)}
CONFIG = {"b001_review_versions": ["3.0", "3.1"]}


def require(ok, message):
    if not ok:
        raise ValueError(message)


def digest_argument(value):
    if not re.fullmatch(r"[a-fA-F0-9]{64}",value):
        raise argparse.ArgumentTypeError("expected a 64-character SHA-256 digest")
    return value.lower()


def sha(data):
    return hashlib.sha256(data).hexdigest()


def file_sha(path):
    with path.open("rb") as stream:
        return hashlib.file_digest(stream,"sha256").hexdigest()


def file_table(root):
    items={}
    for p in root.rglob("*"):
        require(not p.is_symlink() and not p.is_junction(), f"linked delivery member: {p.name}")
        if p.is_file():
            name=p.relative_to(root).as_posix()
            if name not in ("delivery.json","files.sha256.json"):
                items[name]=file_sha(p)
    return items


def check_delivery():
    parser=argparse.ArgumentParser(description="Verify every delivered file using an independently held manifest digest.")
    parser.add_argument("--bundle",required=True,type=Path)
    parser.add_argument("--expected-manifest",required=True,type=digest_argument)
    args=parser.parse_args(sys.argv[2:])
    root=args.bundle.resolve()
    require(file_sha(root/"delivery.json")==args.expected_manifest, "delivery manifest differs")
    manifest=read(root/"delivery.json")
    index=inside(root,manifest["file_index"]["path"])
    require(file_sha(index)==manifest["file_index"]["sha256"], "file index differs")
    expected=read(index)
    require(expected==file_table(root), "delivery member set or content differs")
    print(json.dumps({"commit":manifest["commit"],"root_sha256":manifest["root_sha256"],"files":len(expected)}))


def read(path):
    return json.loads(path.read_bytes())


def write(path, value):
    path.write_text(json.dumps(value, ensure_ascii=False, indent=2), encoding="utf8")


def put(path, data):
    path.parent.mkdir(exist_ok=True, parents=True)
    path.write_bytes(data)


def inside(directory, name):
    relative = Path(name)
    require(not relative.anchor and ".." not in relative.parts, f"invalid relative path: {name}")
    target = (directory / relative).resolve()
    require(target.is_relative_to(directory.resolve()), f"path outside input: {name}")
    return target


def sources(repo, revision, archive):
    commit = subprocess.check_output(["git", "-C", str(repo), "rev-parse", "--verify", "--end-of-options",
                                      revision+"^{commit}"], text=True).strip()
    subprocess.run(["git", "-C", str(repo), "archive", "--format=zip", "--output", str(archive), commit], check=True)
    return commit


def official_inputs(archive, official):
    inventory = json.loads(archive.read(INVENTORY))
    lock = json.loads(archive.read(LOCK))
    for name, item in inventory["project"].items():
        require(sha(archive.read(name)) == item["sha256"], f"Git export and inventory disagree: {name}")
    pins = dict(lock["entries"])
    for name, digest in inventory["official"].items():
        require(pins.get(name, digest) == digest, f"conflicting pin: {name}")
        pins[name] = digest
    data = {name: inside(official, name).read_bytes() for name in pins}
    for name, raw in data.items():
        require(sha(raw) == pins[name], f"official hash mismatch: {name}")
    records = {}
    for name in (BASE, ADVANCED):
        for line in data[name].splitlines():
            row = json.loads(line)
            key = row["rule_id"], row["version"]
            require(key not in records, f"duplicate official rule: {key}")
            records[key] = line
    require(records.keys() == REQUIRED, "expected 62 official rule/version pairs")
    return inventory, lock, data, b"\n".join(records[k] for k in sorted(records))+b"\n"


def verify_construction(art, entries):
    info = read(art/"build_info.json")
    ledger = art/"ledger.csv"
    if info["format"] == "rulepilot-cli1-v1":
        require(not ledger.exists() and "construction_records" not in info, "mixed historical and current layouts")
        return
    require(info["format"] == "rulepilot-cli1-v2", "unknown construction layout")
    advanced = {e["rule_id"]: e for e in entries if e["rule_id"] != "B001"}
    records = info["construction_records"]
    require(records.keys() == advanced.keys(), "construction records differ from manifest")
    with ledger.open(encoding="utf-8", newline="") as stream:
        rows = csv.DictReader(stream)
        require(rows.fieldnames == ["rule_id","rule_version","build_status","artifact_version","artifact_sha256",
                "trace_path","shared_capabilities","build_seconds","manual_edit_count","accuracy","machine_review_rate"],
                "ledger header differs")
        for rule, row in zip(sorted(advanced), rows, strict=True):
            entry = advanced[rule]
            folder = art/entry["path"]
            executor = read(folder/"engine/executor.json")
            policy = read(folder/"policy/policy.json")
            shared = policy["fact_input"] + " | " + policy["facts_contract"]
            require(records[rule] == {"path":entry["path"], "artifact_version":entry["artifact_version"],
                    "sha256":entry["sha256"], "entry_point":executor["entry_point"],
                    "source_record_sha256":executor["source_record_sha256"], "shared_capabilities":shared},
                    f"construction record differs: {rule}")
            require(list(row.values()) == [rule,entry["rule_version"],"built",entry["artifact_version"],
                    entry["sha256"],"build_info.json",shared,"","","",""], f"ledger row differs: {rule}")


def verify(root, expected, inventory, rules, tool, optional_lock):
    art = root/"artifacts"
    receipt = read(root/"trust/build.json")
    require(receipt["status"] == "complete" and receipt["root_sha256"] == expected == tool["path_digest"](art),
            "expected root, independent receipt and artifact tree must agree")
    config = read(root/"trust/config.json")
    current_layout = read(art/"build_info.json")["format"] == "rulepilot-cli1-v2"
    require(isinstance(config, dict) and set(config) <= {
            "build_label", "b001_review_versions", "general", "supplement", "iteration_report"},
            "unexpected build config")
    reviewed = config.get("b001_review_versions", [])
    require(isinstance(reviewed, list) and all(v in ("3.0","3.1") for v in reviewed)
            and len(set(reviewed)) == len(reviewed), "invalid review version configuration")
    label = config.get("build_label", "")
    require(isinstance(label, str) and len(label) <= 64, "invalid build label")
    report_path = art/"iteration_report.json"
    if report_path.exists():
        report = read(report_path)
        require(isinstance(report, dict) and config.get("iteration_report") == report
                and re.fullmatch("[0-9a-f]{64}",str(receipt.get("parent_root_sha256","")))
                and report.get("base_artifact_sha256") == receipt["parent_root_sha256"],
                "candidate report, config or parent receipt differs")
    else:
        require("iteration_report" not in config and "parent_root_sha256" not in receipt,
                "unexpected report or parent receipt")
    if not current_layout:
        require({k:v for k,v in config.items() if k != "iteration_report"} == CONFIG, "unexpected legacy build config")
    require((root/"rules.jsonl").read_bytes() == rules, "source rules differ from Git-pinned official input")
    entries = read(art/"artifact_manifest.json")["entries"]
    require(len(entries) == 62 and {(e["rule_id"],e["rule_version"]) for e in entries} == REQUIRED,
            "manifest membership mismatch")
    pins = {k:v["sha256"] for k,v in inventory["project"].items() if v["role"] == "business_fingerprint"}
    versions = {}
    for entry in entries:
        rule, version = entry["rule_id"], entry["rule_version"]
        require(entry["path"] == f"engine/{rule}/{version}", "wrong entry path")
        folder = inside(art, entry["path"])
        require(tool["path_digest"](folder) == entry["sha256"], f"entry digest mismatch: {rule}/{version}")
        if current_layout:
            policy = {"profile": f"{rule.lower()}-fixed-runtime-v1", "build_label": label}
            for key in ("general","supplement"):
                value = (folder/"rules"/(key+".md")).read_bytes().decode("utf8")
                require(config.get(key,value) == value, f"config rule text differs: {key}")
                policy[key] = value
            if rule == "B001" and version in reviewed:
                policy["review_evidence"] = True
            require(read(folder/"policy/config.json") == policy, f"config differs from entry: {rule}/{version}")
        runtime = read(folder/"shared/runtime.json")["files"]
        project = {k.removeprefix("project/"):h for k,h in runtime.items() if k.startswith("project/")}
        expected_pins = dict(pins)
        if optional_lock and project.get(LOCK) != pins.get(LOCK):
            expected_pins[LOCK] = sha(optional_lock.read_bytes())
        require(project == expected_pins, f"selected commit and artifact project fingerprint differ: {rule}/{version}")
        versions[version if rule=="B001" else rule+"/"+version] = entry["artifact_version"]
    pairs = receipt["artifact_versions"]
    require(len(pairs) == 62 and dict(pairs) == versions, "receipt version map differs from manifest")
    verify_construction(art, entries)
    return versions


def build(archive, destination, inventory, lock, data, rules, python):
    project = destination/"project"
    for name in inventory["project"]:
        put(inside(project, name), archive.read(name))
    contracts = destination/"official-contracts"
    for name, raw in data.items():
        put(inside(contracts, name), raw)
    write(project/LOCK, {**lock,"official_root":str(contracts)})
    put(destination/"trust/deployment-lock.json", (project/LOCK).read_bytes())
    put(destination/"rules.jsonl", rules)
    config = destination/"trust/config.json"
    write(config, CONFIG)
    receipt = destination/"trust/build.json"
    env = {**os.environ, "RULEPILOT_BUILD_RECEIPT":str(receipt)}
    def cli(verb, *args):
        child = subprocess.run([str(python),"-E","-s","-B","-X","utf8","-m","app.cli",verb,*map(str,args)],
                               cwd=project/"backend", env=env, capture_output=True)
        put(destination/"logs"/(verb+".stdout"), child.stdout)
        put(destination/"logs"/(verb+".stderr"), child.stderr)
        require(child.returncode == 0, f"{verb} exited {child.returncode}; see logs/{verb}.stderr")
        return json.loads(child.stdout)
    art = destination/"artifacts"
    result = cli("build", "--rules",destination/"rules.jsonl","--config",config,"--out",art)
    put(receipt, (destination/"logs/build.stdout").read_bytes())
    root = result["root_sha256"]
    loaded = cli("load","--artifacts",art,"--config",config,"--root-sha256",root,"--rule-id","R055","--rule-version","3.0")
    require(loaded["status"] == "verified", "fresh child could not load the new build")
    return root


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    for name in ("repo","official","out"):
        parser.add_argument("--"+name,required=True,type=Path)
    parser.add_argument("--commit",default="HEAD",help="Git revision to export and verify")
    mode=parser.add_mutually_exclusive_group(required=True)
    mode.add_argument("--sealed",type=Path,help="Directory containing artifacts/, trust/ and rules.jsonl")
    mode.add_argument("--rebuild",action="store_true")
    parser.add_argument("--expected-root",type=digest_argument,help="Independent SHA-256, required with --sealed")
    parser.add_argument("--python",type=Path,help="Provisioned interpreter for --rebuild; defaults to this interpreter")
    parser.add_argument("--public-outputs",type=Path,help="Original public.jsonl and annotations.jsonl plus traces, for --sealed")
    parser.add_argument("--evidence-index",type=Path,help="Original verification.json with root_sha256 and file_sha256")
    parser.add_argument("--evidence-sha256",type=digest_argument,help="Optional separately trusted digest of that verification.json")
    args=parser.parse_args()
    if bool(args.public_outputs)!=bool(args.evidence_index) or args.evidence_sha256 and not args.evidence_index:
        parser.error("give --public-outputs and --evidence-index together")
    if args.sealed and not args.expected_root:
        parser.error("--sealed requires an independent --expected-root SHA-256")
    if args.rebuild and (args.expected_root or args.public_outputs) or args.sealed and args.python:
        parser.error("sealed evidence and rebuild arguments cannot be mixed")
    out,official,repo = (p.resolve() for p in (args.out,args.official,args.repo))
    protected=[official,repo/".git"]+[p.resolve() for p in (args.sealed,args.public_outputs) if p]
    require(not any(out.is_relative_to(p) for p in protected), "output overlaps protected source")
    out.mkdir(parents=True,exist_ok=False)
    package=out/"source.zip"
    commit=sources(repo,args.commit,package)
    with zipfile.ZipFile(package) as archive:
        inventory,lock,data,rules=official_inputs(archive,official)
        ns={"__name__":"rulepilot_pinned_hash"}
        exec(compile(data[HASH_TOOL],HASH_TOOL,"exec"),ns)
        if args.sealed:
            source=args.sealed.resolve()
            side=source/"trust/deployment-lock.json"
            if side.exists():
                migrated=read(side)
                require("official_root" in migrated and {**migrated,"official_root":lock["official_root"]}==lock,
                        "deployment lock changed fields other than the official path")
            expected=args.expected_root
            verify(source,expected,inventory,rules,ns,side if side.exists() else None)
            shutil.copytree(source/"artifacts",out/"artifacts")
            for name in ("trust/config.json","trust/build.json","rules.jsonl"):
                put(out/name,(source/name).read_bytes())
            if side.exists():put(out/"trust/deployment-lock.json",side.read_bytes())
        else:
            expected=build(archive,out,inventory,lock,data,rules,(args.python or Path(sys.executable)).resolve())
        side=out/"trust/deployment-lock.json"
        versions=verify(out,expected,inventory,rules,ns,side if side.exists() else None)
    evidence={}
    if args.public_outputs:
        from public_evidence import collect
        evidence=collect(args.public_outputs.resolve(),official,out,expected,versions,args.evidence_index.resolve(),args.evidence_sha256)
    manifest={"format":"rulepilot-local-delivery-1","mode":"sealed" if args.sealed else "rebuild",
              "commit":commit,"source":{"path":"source.zip","sha256":sha(package.read_bytes())},
              "root_sha256":expected,"entries":len(versions),"artifacts":"artifacts","receipt":"trust/build.json",
              "receipt_sha256":sha((out/"trust/build.json").read_bytes()),"rules":"rules.jsonl","config":"trust/config.json",
              "evidence":evidence}
    if (out/"artifacts/ledger.csv").is_file():
        manifest["ledger"] = "artifacts/ledger.csv"
    if (out/"artifacts/iteration_report.json").is_file():
        manifest["iteration_report"] = "artifacts/iteration_report.json"
        manifest["parent_root_sha256"] = read(out/"trust/build.json")["parent_root_sha256"]
    index=out/"files.sha256.json"
    write(index,file_table(out))
    manifest["file_index"]={"path":index.name,"sha256":file_sha(index)}
    manifest["input_sha256"]={"rules":file_sha(out/"rules.jsonl"),"config":file_sha(out/"trust/config.json")}
    write(out/"delivery.json",manifest)
    print(json.dumps(manifest,ensure_ascii=False))

if __name__=="__main__":
    if sys.argv[1:2]==["check"]:
        check_delivery()
    else:
        main()
