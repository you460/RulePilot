"""使用已安装候选的正式 CLI 生成一批独立的公开结果。"""
import argparse
import hashlib
import json
import os
from pathlib import Path
import subprocess
import tempfile

def load(path):
    return json.loads(path.read_bytes())

def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--install", type=Path, required=True, help="启动工作台.py 的 --out 目录")
    args = parser.parse_args()
    install = args.install.resolve()
    receipt = load(install/"安装结果.json")
    public = Path(receipt["official"])/"03_公开开发集"
    work = install/"work"
    python = install/"env/Scripts/python.exe"
    root = Path(tempfile.mkdtemp(prefix="公开复现-", dir=install.parent))
    print("本次复现目录",root,flush=True)
    out = root/"输出"
    trust = root/"收据"
    out.mkdir()
    trust.mkdir()
    artifacts = root/"artifacts"
    env = {k:v for k,v in os.environ.items() if not k.startswith("RULEPILOT_") and k!="DASHSCOPE_API_KEY"}
    def run(command,*options):
        argv=[python,"-B","-X","utf8",work/"run.py",command,*map(str,options)]
        print(subprocess.list2cmdline(list(map(str,argv))),flush=True)
        return subprocess.run(argv,cwd=work,env=env,stdout=subprocess.PIPE,check=True).stdout
    config = trust/"config.json"
    config.write_bytes((work/"trust/config.json").read_bytes())
    built = trust/"build.json"
    built.write_bytes(run("build","--rules",work/"rules.jsonl","--config",config,"--out",artifacts))
    if load(built)["status"]!="complete":
        raise RuntimeError("构建未完成，请核对收据。")
    env["RULEPILOT_BUILD_RECEIPT"]=str(built)
    units=public/"inputs/audit_inputs.jsonl"
    audit=out/"审核.jsonl"
    audit_run=json.loads(run("infer","--input",units,"--artifacts",artifacts,"--out",audit))
    ann=public/"标注样例/inputs"
    annotations=out/"标注.jsonl"
    ann_run=json.loads(run("annotate","--input",ann/"tasks.jsonl","--targets",ann/"targets.jsonl",
                           "--artifacts",artifacts,"--out",annotations))
    for plugin in ("quality","evidence"):
        options=["--artifact-receipt",built,hashlib.sha256(built.read_bytes()).hexdigest()] if plugin=="quality" else []
        run("evaluate","--plugin",plugin,"--inputs",units,"--outputs",audit,
            "--references",public/"references/audit_gold.jsonl","--out",out/(plugin+".json"),*options)
    report={"构建版本":len(load(built)["artifact_versions"]),"审核":audit_run,"标注":ann_run}
    for plugin in ("quality","evidence"):
        data=load(out/(plugin+".json"))
        report[plugin]={"metrics":data["metrics"],"errors":data["errors"]}
    for key,batch in [("审核",audit_run),("标注",ann_run)]:
        trace=load(Path(batch["trace"]))
        first=trace["records"][0]
        print(key,"轨迹",batch["trace"],"首条审核 ID",first["audit_unit_id"],flush=True)
    (root/"本次结果.json").write_text(json.dumps(report,ensure_ascii=False,indent=2),"utf8")
    print(json.dumps(report,ensure_ascii=False,indent=2))

if __name__=="__main__":
    main()

