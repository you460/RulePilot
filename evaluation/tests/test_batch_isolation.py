import hashlib
import json
from pathlib import Path
import shutil
import subprocess
import sys

ROOT = Path(__file__).resolve().parents[2]
EVAL = ROOT / "evaluation"


def sha(path):
    return hashlib.sha256(path.read_bytes()).hexdigest()


def write(path,obj):
    path.write_text(json.dumps(obj,ensure_ascii=False)+"\n","utf8")


def test_batch_isolation(tmp_path):
    data = tmp_path / "inputs"
    data.mkdir()
    png = data / "page.png"
    subprocess.run(["powershell.exe","-NoProfile","-NonInteractive","-File",
                    str(EVAL/"tests/evidence_page.ps1"),str(png)],check=True,timeout=30)
    ids = dict(audit_unit_id="batch-unit",rule_id="TEST",rule_version="1")
    inputs, outputs, refs = data/"tasks.jsonl",tmp_path/"outputs.jsonl",tmp_path/"synthetic-truth.jsonl"
    write(inputs,dict(**ids,sample_id="batch-sample", review_date="2030-01-01",metadata={},materials=[
        dict(material_id="m",page_index=1,role="package_photos",media_type="image/png",relative_path=png.name)]))
    write(outputs,dict(**ids,execution_status="completed",label="pass",applicability="applicable",reason_code="test",
        reason="fixture",artifact_version="fixture",trace_id="test",latency_ms=1,cost_units=None,
        evidence=[dict(material_id="m",page_index=1,bbox=[.07,.06,.55,.29],fact="CODE: 324678")]))
    write(refs,dict(**ids,label="pass",applicability="applicable"))
    tracked=[inputs,outputs,refs,png,ROOT/"backend/app/cli/__main__.py",EVAL/"registry.json"]
    before={str(p):sha(p) for p in tracked}
    base=[sys.executable,"-B","-m","app.evaluation_batch"]
    def batch(prefix,plugins,status):
        args=[*prefix,"--plugins",*plugins,"--inputs",str(inputs),"--outputs",str(outputs),"--references",str(refs),
              "--out-dir",str(tmp_path/"runs")]
        result=subprocess.run(args,cwd=ROOT/"backend",capture_output=True,timeout=150)
        assert result.returncode==status,(result.stdout,result.stderr)
        summary=json.loads(result.stdout)
        index=Path(summary["index"])
        rows=json.loads(index.read_bytes())["results"]
        assert [row["plugin_id"] for row in rows]==plugins
        for row in rows:
            if row["report"]:
                assert sha(index.parent/row["report"])==row["report_sha256"]
        assert {str(p):sha(p) for p in tracked}==before
        return index,rows
    healthy,good=batch(base,["quality","evidence"],0)
    assert json.loads((healthy.parent/good[0]["report"]).read_bytes())["metrics"]["quality"]==1
    assert json.loads((healthy.parent/good[1]["report"]).read_bytes())["metrics"]["supported"]==1

    # The disposable registry includes unchanged healthy plugin sources. Only
    # this test launcher selects it; the normal batch command takes IDs only.
    test_root=tmp_path/"replica"
    local=test_root/"evaluation"
    local.mkdir(parents=True)
    for name in ("conclusion","evidence"):
        shutil.copytree(EVAL/name,local/name)
    cli=test_root/"backend/app/cli"
    cli.mkdir(parents=True)
    shutil.copyfile(ROOT/"backend/app/cli/windows_ocr.ps1",cli/"windows_ocr.ps1")
    config=json.loads((EVAL/"registry.json").read_bytes())
    for name,body in [("crash","raise RuntimeError('test crash')"),("hang","import time; time.sleep(120)"),
                      ("disabled","raise AssertionError('must not run')")]:
        path=local/name
        path.mkdir()
        write(path/"manifest.json",dict(plugin_id=name,plugin_version="test",input_schema_version="1.3.1",
                                        entrypoint="fixture:evaluate"))
        (path/"fixture.py").write_text("def evaluate(inputs,outputs,references,context):\n    "+body+"\n","utf8")
        config[name]=dict(directory=name,enabled=name!="disabled",timeout_seconds=1 if name=="hang" else 10)
    registry=local/"registry.json"
    write(registry,config)
    probe=[sys.executable,"-I","-B",str(EVAL/"tests/batch_process_probe.py"),str(registry)]
    log=tmp_path/"worker-events.json"
    mixed,rows=batch([*probe,str(log)],["quality","crash","hang","disabled","evidence"],1)
    assert [r["status"] for r in rows]==["complete","error","error","disabled","complete"]
    for i,code in enumerate(("plugin_failed","plugin_timeout","plugin_disabled"),1):
        report=json.loads((mixed.parent/rows[i]["report"]).read_bytes())
        assert report["metrics"]=={} and report["errors"][0]["code"]==code
    assert rows[3]["worker_pid"] is None
    assert [rows[i]["report_sha256"] for i in (0,4)]==[g["report_sha256"] for g in good]
    events=json.loads(log.read_bytes())
    assert [e["event"] for e in events]==["start","exit"]*4
    assert [e["pid"] for e in events[::2]]==[rows[i]["worker_pid"] for i in (0,1,2,4)]
    assert [e["pid"] for e in events[1::2]]==[e["pid"] for e in events[::2]]
    assert [e["code"] for e in events[1::2]]==[rows[i]["worker_exit"] for i in (0,1,2,4)]
    assert [Path(e["plugin_dir"]).name for e in events[::2]]==["conclusion","crash","hang","evidence"]
    assert events[5]["time_ns"]<events[6]["time_ns"]
    config["evidence"]["enabled"]=False
    disabled_registry=local/"disabled-registry.json"
    write(disabled_registry,config)
    log2=tmp_path/"disabled-events.json"
    disabled,pair=batch([*probe[:-1],str(disabled_registry),str(log2)],["evidence","quality"],0)
    assert pair[0]["status"]=="disabled" and pair[1]["report_sha256"]==good[0]["report_sha256"]
    assert [Path(e["plugin_dir"]).name for e in json.loads(log2.read_bytes()) if e["event"]=="start"]==["conclusion"]
    write(tmp_path/"checks.json",dict(healthy=str(healthy),mixed=str(mixed),disabled=str(disabled),
          before=before,after={str(p):sha(p) for p in tracked}))
