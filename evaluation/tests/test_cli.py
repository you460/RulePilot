"""CLI acceptance uses invented records. Test registrations live only under tmp_path."""
from contextlib import ExitStack
import ctypes
from ctypes import wintypes
import hashlib
import json
import os
from pathlib import Path
import subprocess
import sys

import pytest

ROOT = Path(__file__).resolve().parents[2]
BACKEND = ROOT / "backend"


def put(path, obj):
    path.write_text(json.dumps(obj, ensure_ascii=False) + "\n", encoding="utf-8")


def sha(path):
    return hashlib.sha256(path.read_bytes()).hexdigest()


def command(args, registry=None, env=None):
    prefix = [sys.executable, "-B", "-m", "app.cli"]
    if registry:
        # Only the acceptance process selects the temporary registration file.
        prefix = [sys.executable, "-B", "-c",
                  "import sys;from pathlib import Path;from app import evaluation;"
                  "evaluation.REGISTRY=Path(sys.argv.pop(1));from app.cli.__main__ import main;"
                  "raise SystemExit(main())", str(registry)]
    return subprocess.run([*prefix,*map(str,args)], cwd=BACKEND, env=env, capture_output=True, timeout=260)


@pytest.fixture
def files(tmp_path):
    folder = tmp_path / "synthetic-evaluator"
    folder.mkdir()
    paths = [folder/f"{k}.jsonl" for k in ("inputs","outputs","references")]
    keys = dict(audit_unit_id="unit-eval-only",rule_id="SYNTH",rule_version="1")
    put(paths[0], dict(**keys,sample_id="sample",metadata={},materials=[],review_date="2030-01-01"))
    put(paths[1], dict(**keys,execution_status="completed",label="pass",applicability="applicable",
                       reason_code="test",reason="synthetic",evidence=[],artifact_version="fixture",
                       trace_id="test",latency_ms=1,cost_units=None))
    put(paths[2], dict(**keys,label="pass",applicability="applicable"))
    return paths


def evaluate(files, out, plugin="quality", registry=None):
    args = ["evaluate","--plugin",plugin,"--inputs",files[0],"--outputs",files[1],
            "--references",files[2],"--out",out]
    return command(args,registry)


def test_real_command(files,tmp_path):
    hashes = list(map(sha,files))
    reports=[]
    for i in range(2):
        out=tmp_path/"out"/f"report-{i}.json"
        result=evaluate(files,out)
        assert result.returncode==0,result.stderr
        receipt=json.loads(result.stdout)
        report=json.loads(out.read_bytes())
        assert receipt["worker_pid"] and receipt["worker_exit"]==0 and receipt["report_sha256"]==sha(out)
        assert list(receipt["input_sha256"].values())==hashes and report["metrics"]["quality"]==1
        put(tmp_path/f"receipt-{i}.json",receipt)
        reports.append(out.read_bytes())
    assert reports[0]==reports[1] and list(map(sha,files))==hashes


def test_bad_reference(files,tmp_path):
    put(files[2],{"audit_unit_id":"bad"})
    before=list(map(sha,files))
    out=tmp_path/"report.json"
    result=evaluate(files,out)
    assert result.returncode==1
    report=json.loads(out.read_bytes())
    assert report["errors"][0]["code"]=="invalid_evaluation_data" and report["metrics"]=={}
    assert list(map(sha,files))==before


def test_unknown_alias_and_parse_error(files,tmp_path):
    before=list(map(sha,files))
    report=tmp_path/"unknown.json"
    result=evaluate(files,report,"os:system")
    assert result.returncode==1 and json.loads(result.stderr)["error"]=="plugin_not_registered" and not report.exists()
    put(tmp_path/"unknown-status.json",json.loads(result.stderr))
    result=evaluate(files,files[2])
    assert result.returncode==1 and json.loads(result.stderr)["error"]=="report_overlaps_evaluation_input"
    put(tmp_path/"overlap-status.json",json.loads(result.stderr))
    assert list(map(sha,files))==before
    files[1].write_text("{bad json","utf8")
    result=evaluate(files,report)
    receipt=json.loads(result.stdout)
    assert result.returncode==1 and receipt["worker_pid"] is None and receipt["errors"][0]["code"]=="invalid_evaluation_input"


def test_faults_then_healthy(files,tmp_path):
    before=list(map(sha,files))
    expected={"disabled":"plugin_disabled","hang":"plugin_timeout","crash":"plugin_failed",
              "invalid":"plugin_invalid_output","nonnumeric":"plugin_invalid_output","mutate":"plugin_mutated_input"}
    actions={"disabled":"raise AssertionError()", "hang":"import time; time.sleep(60)",
             "crash":"raise RuntimeError('synthetic failure')","invalid":"return {'broken':True}",
             "nonnumeric":"return float('nan')","mutate":"inputs.clear(); return {}"}
    registry=tmp_path/"registry.json"
    records={}
    receipts={}
    for name,action in actions.items():
        folder=tmp_path/name
        folder.mkdir()
        records[name]={"directory":name,"enabled":name!="disabled","timeout_seconds":0.6 if name=="hang" else 10}
        put(folder/"manifest.json",dict(plugin_id=name,plugin_version="test",input_schema_version="1.3.1",entrypoint="fixture:evaluate"))
        (folder/"fixture.py").write_text("def evaluate(inputs,outputs,references,context):\n    "+action+"\n","utf8")
    put(registry,records)
    for name,code in expected.items():
        out=tmp_path/(name+".json")
        result=evaluate(files,out,name,registry)
        report=json.loads(out.read_bytes())
        receipt=json.loads(result.stdout)
        assert result.returncode==1 and report["errors"][0]["code"]==code and report["metrics"]=={}
        assert (receipt["worker_pid"] is None)==(name=="disabled")
        receipts[name]=receipt
        assert list(map(sha,files))==before
    result=evaluate(files,tmp_path/"healthy.json")
    assert result.returncode==0 and json.loads((tmp_path/"healthy.json").read_bytes())["metrics"]["quality"]==1
    receipts["following_quality"]=json.loads(result.stdout)
    put(tmp_path/"receipts.json",receipts)


def test_other_commands_with_eval_files_exclusively_locked(files,tmp_path):
    # Mandatory Windows file sharing blocks opens from child processes as well.
    kernel=ctypes.WinDLL("kernel32",use_last_error=True)
    create=kernel.CreateFileW
    create.argtypes=[wintypes.LPCWSTR,wintypes.DWORD,wintypes.DWORD,ctypes.c_void_p,
                     wintypes.DWORD,wintypes.DWORD,wintypes.HANDLE]
    create.restype=wintypes.HANDLE
    kernel.CloseHandle.argtypes=[wintypes.HANDLE]
    sys.path.insert(0,str(BACKEND))
    from app.cli.official import sources
    public=sources()
    trust=tmp_path/"trust"
    trust.mkdir()
    records=map(json.loads,public["01_规则包/基础规则版本.jsonl"].splitlines())
    put(trust/"rules.jsonl",next(r for r in records if r["rule_id"]=="B001" and r["version"]=="3.0"))
    put(trust/"config.json",{})
    tasks=tmp_path/"business-input"
    tasks.mkdir()
    put(tasks/"tasks.jsonl",dict(audit_unit_id="business-only",sample_id="sample",rule_id="B001",rule_version="3.0",
        review_date="2030-01-01",metadata={"market":"Q","category":"桌面灯","power_mode":"可充电",
        "declared_model":"MODEL","package_longest_edge_mm":90},materials=[]))
    dest=tmp_path/"predictions"
    dest.mkdir()
    before=list(map(sha,files))
    with ExitStack() as stack:
        for path in files:
            handle=create(str(path),0x80000000,0,None,3,0,None)
            assert handle!=ctypes.c_void_p(-1).value
            stack.callback(kernel.CloseHandle,handle)
            with pytest.raises(PermissionError):
                path.read_bytes()
        b=command(["build","--rules",trust/"rules.jsonl","--config",trust/"config.json","--out",tmp_path/"build"])
        assert b.returncode==0,b.stderr
        receipt=trust/"receipt.json"
        receipt.write_bytes(b.stdout)
        load=command(["load","--artifacts",tmp_path/"build","--config",trust/"config.json",
                      "--root-sha256",json.loads(b.stdout)["root_sha256"],"--rule-id","B001","--rule-version","3.0"])
        assert load.returncode==0 and json.loads(load.stdout)["status"]=="verified",load.stderr
        pred=dest/"predictions.jsonl"
        result=command(["infer","--input",tasks/"tasks.jsonl","--artifacts",tmp_path/"build","--out",pred],
                       env={**os.environ,"RULEPILOT_BUILD_RECEIPT":str(receipt)})
        assert result.returncode==0,result.stderr
        record=json.loads(pred.read_bytes())
        assert record["execution_status"]=="completed" and record["audit_unit_id"]=="business-only"
        targets=tasks/"empty-targets.jsonl"
        targets.write_bytes(b"")
        ann=command(["annotate","--input",tasks/"tasks.jsonl","--targets",targets,"--artifacts",tmp_path/"build",
                     "--out",dest/"annotations.jsonl"],env={**os.environ,"RULEPILOT_BUILD_RECEIPT":str(receipt)})
        assert ann.returncode==0 and json.loads(ann.stdout)["annotations"]==0,ann.stderr
        feedback = tmp_path / "feedback.json"
        put(feedback, dict(schema_version="1.3.1", feedback_id="isolation",
                           base_artifact_sha256=json.loads(b.stdout)["root_sha256"], items=[]))
        result = command(["iterate", "--base", tmp_path/"build", "--feedback", feedback,
                          "--input", tasks/"tasks.jsonl", "--out", tmp_path/"candidate"],
                         env={**os.environ, "RULEPILOT_BUILD_RECEIPT":str(receipt)})
        assert result.returncode == 0, result.stderr
        assert json.loads(result.stdout)["action"] == "no_change"
    assert list(map(sha,files))==before
    put(tmp_path/"isolation.json",dict(eval_input_hashes=before,exclusive_read_denied=3,build_exit=b.returncode,
        infer_exit=0,load_exit=load.returncode,annotate_empty_targets_exit=ann.returncode,iterate_exit=result.returncode,artifact_version=record["artifact_version"]))
