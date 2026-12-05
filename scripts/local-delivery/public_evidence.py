"""Transport two explicit public replay groups without consulting historical absolute paths."""
import json
from pathlib import PureWindowsPath
from deliver import inside, put, read, require, sha, write


def rows(raw):
    return [json.loads(line) for line in raw.splitlines() if line.strip()]


def unique(records, key):
    keyed = {r[key]:r for r in records}
    require(len(keyed)==len(records), "duplicate "+key)
    return keyed


def collect(outputs, official, destination, root, versions, index, expected_index):
    receipt=index.read_bytes()
    if expected_index:
        require(sha(receipt)==expected_index, "evidence receipt digest differs")
    recorded=json.loads(receipt)
    require(recorded["root_sha256"]==root, "evidence receipt belongs to a different artifact root")
    digests={}
    for name,digest in recorded["file_sha256"].items():
        path=PureWindowsPath(name)
        if path.parent.name=="outputs":
            require(path.name not in digests, "ambiguous archived filename")
            digests[path.name]=digest
    def preserved(source, target):
        raw=source.read_bytes()
        require(digests.get(source.name)==sha(raw), "evidence file differs from original receipt: "+source.name)
        put(target,raw)
        return raw
    base=official/"03_公开开发集"
    info={}
    for kind,taskfile in (("public",base/"inputs/audit_inputs.jsonl"),("annotations",base/"标注样例/inputs/tasks.jsonl")):
        folder=destination/"evidence"/kind
        output=kind+".jsonl"
        matches=list(outputs.glob(output+".*.trace.json"))
        require(len(matches)==1, "expected one trace for "+kind)
        predraw=preserved(inside(outputs,output),folder/"results.jsonl")
        trace=json.loads(preserved(inside(outputs,matches[0].name),folder/"trace.json"))
        raw=taskfile.read_bytes()
        require(trace["root_sha256"]==root and trace["artifact_versions"]==versions and trace["input_sha256"]==sha(raw),
                "trace has different root, versions or input")
        put(folder/"inputs/tasks.jsonl",raw)
        tasks=unique(rows(raw),"audit_unit_id")
        records=unique(trace["records"],"audit_unit_id")
        require(records.keys()==tasks.keys(),"trace coverage mismatch")
        outputs_by_id=unique(rows(predraw),"audit_unit_id" if kind=="public" else "annotation_id")
        if kind=="public":
            require(outputs_by_id.keys()==tasks.keys(),"audit output coverage mismatch")
        else:
            targets=(taskfile.parent/"targets.jsonl").read_bytes()
            require(trace["targets_sha256"]==sha(targets),"annotation targets differ")
            put(folder/"inputs/targets.jsonl",targets)
            wanted=unique(rows(targets),"annotation_id")
            require(wanted.keys()==outputs_by_id.keys(),"annotation coverage mismatch")
            for key,row in outputs_by_id.items():
                require(all(row[k]==wanted[key][k] for k in ("audit_unit_id","material_id","page_index")),
                        "annotation points to a different unit or page")
        images={}
        for uid,task in tasks.items():
            rec=records[uid]
            rule,ver=task["rule_id"],task["rule_version"]
            pred=outputs_by_id[uid] if kind=="public" else rec["prediction"]
            require((rec["rule_id"],rec["rule_version"])==(rule,ver) and pred["audit_unit_id"]==uid
                    and (pred["rule_id"],pred["rule_version"])==(rule,ver) and pred["trace_id"]==rec["trace_id"]
                    and pred["artifact_version"]==versions[ver if rule=="B001" else rule+"/"+ver],
                    "rule, trace or artifact version mismatch")
            materials={(m["material_id"],m["page_index"]):m for m in task["materials"]}
            for m in materials.values():
                name=m["relative_path"]
                if name not in images:
                    image=inside(taskfile.parent,name).read_bytes()
                    put(inside(folder/"inputs",name),image)
                    images[name]=sha(image)
            for obs in rec["observations"]:
                m=obs["material"]
                require(materials[(m["material_id"],m["page_index"])]==m and images[m["relative_path"]]==obs["sha256"],
                        "observation page or image hash mismatch")
            for ev in pred["evidence"]:
                require((ev["material_id"],ev["page_index"]) in materials,"evidence points outside the task")
        info[kind]={"rows":len(outputs_by_id),"tasks":len(tasks),"images":len(images),
                    "output":f"evidence/{kind}/results.jsonl","trace":f"evidence/{kind}/trace.json",
                    "input":f"evidence/{kind}/inputs/tasks.jsonl","output_sha256":sha(predraw)}
    put(destination/"evidence/original-verification.json",receipt)
    info["receipt"]={"path":"evidence/original-verification.json","sha256":sha(receipt),
                     "externally_pinned":expected_index is not None}
    return info
