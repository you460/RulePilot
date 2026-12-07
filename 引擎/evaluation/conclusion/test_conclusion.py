"""Synthetic-only acceptance. Run as a script with a fresh --out directory."""
import argparse
import copy
import hashlib
import json
import math
from pathlib import Path
import subprocess
import sys

WORKER = Path(__file__).with_name("worker.py").resolve()


def vector(truth, labels):
    inputs, outputs, refs = [], [], []
    for n, label in enumerate(truth):
        uid = f"synthetic-{n}"
        keys = dict(audit_unit_id=uid, rule_id="TEST", rule_version="1.0")
        inputs.append(dict(**keys, sample_id=uid, review_date="2030-01-01", metadata={}, materials=[]))
        refs.append(dict(**keys, label=label, applicability="applicable"))
        if n < len(labels):
            outputs.append(dict(**keys, execution_status="completed", label=labels[n], applicability="applicable",
                                reason_code="synthetic", reason="test vector", evidence=[], artifact_version="synthetic-v1",
                                trace_id=uid, latency_ms=1, cost_units=None))
    return dict(inputs=inputs, outputs=outputs, references=refs,
                context=dict(schema_version="1.3.1", purpose="synthetic_acceptance"))


def cases():
    p, r, a = "pass", "reject", "ambiguous"
    data = vector([p]*6+[r,p,a,a], [p]*5+[r]+[a]*4)
    data["outputs"][-1]["applicability"] = "unknown"
    yield "regular",data,dict(all=10,correct=6,accuracy=.6,machine_review_rate=.6,machine_accuracy=5/6,
                              applicability_accuracy=.9,label_only_accuracy=.7,correct_decisive_coverage=5/8,quality=.6075)
    yield "uncertain64",vector([p]*26+[r]*26+[a]*12,[a]*64),dict(all=64,correct=12,invalid=0,accuracy=.1875,
                                machine_review_rate=0,machine_accuracy=None,correct_decisive_coverage=0,quality=.13125)
    yield "missing",vector([p,r],[]),dict(all=2,missing=2,accuracy=0,machine_review_rate=0,machine_accuracy=None,quality=0)
    yield "empty",vector([],[]),dict(all=0,accuracy=None,machine_review_rate=None,machine_accuracy=None,quality=None)
    yield "no_binary_truth",vector([a,a],[p,a]),dict(binary_truth=0,accuracy=.5,correct_decisive_coverage=.5,quality=.5)
    data = vector([p]*7,[p]*7)
    rows = data["outputs"]
    rows.append(dict(rows[0]))
    rows[1].update(execution_status="error",label=None,error_code="synthetic_timeout")
    rows[2]["label"] = "invalid"
    rows[3]["rule_version"] = "2.0"
    rows[4]["artifact_version"] = "wrong"
    rows[5]["evidence"] = [dict(material_id="unknown",page_index=1,fact="test")]
    rows.extend([dict(rows[6],audit_unit_id="extra"), {}])
    data["context"]["artifact_versions"] = {"TEST@1.0":"synthetic-v1"}
    yield "errors",data,dict(all=7,invalid=5,error=1,correct=1,extraneous=1,unidentified_invalid_records=1,
                             accuracy=1/7,machine_review_rate=1/7,machine_accuracy=1,quality=1/7)
    data=vector([p,r,p,r],[p,p,p,p])
    baseline=copy.deepcopy(data["outputs"])
    for i in (2,3):
        for group in (data["inputs"],data["references"],data["outputs"],baseline):
            group[i]["rule_version"]="2.0"
    baseline[0]["label"]=r
    baseline[1]["label"]=r
    data["context"]["baseline_outputs"]=baseline
    yield "comparison",data,dict(all=4,correct=2,quality=.5)
    for name in ("bad_context","bad_reference","duplicate_inputs","foreign_reference","wrong_reference_version"):
        data=vector([p],[p])
        if name=="bad_context": data["context"]["schema_version"]="1.0"
        if name=="bad_reference": data["references"][0]["label"]="invalid"
        if name=="duplicate_inputs": data["inputs"]*=2
        if name=="foreign_reference": data["references"][0]["audit_unit_id"]="other"
        if name=="wrong_reference_version": data["references"][0]["rule_version"]="other"
        yield name,data,None


def digest(path):
    return hashlib.sha256(path.read_bytes()).hexdigest()


def run(out):
    out.mkdir(parents=True,exist_ok=False)
    summary={}
    for name, data, expected in cases():
        folder=out/name
        folder.mkdir()
        paths={}
        for k in ("inputs","outputs","references"):
            path=folder/(k+".jsonl")
            path.write_bytes(b"".join((json.dumps(r)+"\n").encode() for r in data[k]))
            paths[k]=path
        paths["context"]=folder/"context.json"
        paths["context"].write_text(json.dumps(data["context"]),"utf8")
        before={k:digest(path) for k,path in paths.items()}
        args={k:[json.loads(line) for line in paths[k].read_bytes().splitlines()] for k in ("inputs","outputs","references")}
        args["context"]=json.loads(paths["context"].read_bytes())
        reports=[]
        pids=[]
        for _ in range(2):
            with subprocess.Popen([sys.executable,"-I","-B",str(WORKER)],stdin=subprocess.PIPE,
                                  stdout=subprocess.PIPE,stderr=subprocess.PIPE) as proc:
                raw,err=proc.communicate(json.dumps(args).encode(),timeout=20)
                assert proc.returncode==0,err
                pids.append(proc.pid)
            reports.append(raw)
        assert reports[0]==reports[1]
        after={k:digest(path) for k,path in paths.items()}
        assert before==after
        report=json.loads(reports[0])
        assert set(report)=={"plugin_id","plugin_version","input_schema_version","metrics","diagnostics","errors"}
        assert (report["plugin_id"],report["plugin_version"],report["input_schema_version"])==("quality","1.0.0","1.3.1")
        metrics=report["metrics"]
        if expected is None:
            assert not metrics and report["errors"][0]["code"]=="invalid_evaluation_data"
        else:
            assert not report["errors"]
            for key,value in expected.items():
                if value is None: assert metrics[key] is None
                else: assert math.isclose(metrics[key],value,abs_tol=1e-12,rel_tol=0),(name,key,metrics[key],value)
        rows=report["diagnostics"]
        if name=="comparison":
            assert [r["change"] for r in rows]==["fixed","new_error","unchanged","unchanged"]
            assert [r["rule_version"] for r in rows]==["1.0","1.0","2.0","2.0"]
        if name=="errors":
            assert [r["issues"] for r in rows[:6]]==[["duplicate_output"],[],["invalid_label"],
                ["wrong_unit_rule_or_version"],["artifact_version_not_executed"],["evidence_material_page_not_in_input"]]
            assert rows[1]["error_code"]=="synthetic_timeout"
        if name=="regular": assert rows[-1]["label_correct"] and not rows[-1]["applicability_correct"]
        if name=="empty": assert rows[-1]["code"]=="empty_reference_set"
        (folder/"report.json").write_bytes(reports[0])
        summary[name]=dict(expected=expected,observed={k:metrics[k] for k in expected or {}},
                           errors=report["errors"],before=before,after=after,pids=pids,
                           report_sha256=hashlib.sha256(reports[0]).hexdigest(),identical_repeats=True)
    (out/"checks.json").write_text(json.dumps(summary,indent=2),"utf8")
    print(f"{len(summary)} synthetic cases passed; {2*len(summary)} isolated workers")


if __name__=="__main__":
    parser=argparse.ArgumentParser()
    parser.add_argument("--out",required=True,type=Path)
    run(parser.parse_args().out)
