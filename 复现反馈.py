"""在隔离的工作副本中实测 B001 反馈、保护门槛、激活和回滚。"""
import argparse,hashlib,json,os,shutil,socket,subprocess,sys,tempfile,time
from pathlib import Path
from urllib.request import Request,urlopen
from urllib.error import URLError
from concurrent.futures import ThreadPoolExecutor

def read(p):return json.loads(Path(p).read_bytes())
def rows(p):return list(map(json.loads,Path(p).read_bytes().splitlines()))
def save(p,value):
    p.parent.mkdir(exist_ok=True,parents=True)
    p.write_text(json.dumps(value,ensure_ascii=False,indent=2),"utf8")
def hashes(root):
    return {p.relative_to(root).as_posix():hashlib.sha256(p.read_bytes()).hexdigest() for p in root.rglob("*") if p.is_file()}

def main():
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--install",required=True,type=Path)
    install=parser.parse_args().install.resolve()
    py=install/"env/Scripts/python.exe"
    source=Path(__file__).resolve().with_name("遮挡保护样例")
    out=Path(tempfile.mkdtemp(prefix="反馈复现-",dir=install.parent))
    print(out,flush=True)
    work=out/"工作区"
    shutil.copytree(install/"work",work,ignore=shutil.ignore_patterns("artifacts*","trust","runtime","__pycache__"))
    env={k:v for k,v in os.environ.items() if not k.startswith("RULEPILOT_") and k!="DASHSCOPE_API_KEY"}
    def cli(args,receipt=None,backend=False):
        child=dict(env)
        if receipt:child["RULEPILOT_BUILD_RECEIPT"]=str(receipt)
        ret=subprocess.run([py,"-B","-X","utf8",*map(str,args)],cwd=work/"backend" if backend else work,env=child,stdout=subprocess.PIPE,check=True)
        return json.loads(ret.stdout)
    def infer(receipt,group,dest):
        dest.parent.mkdir(exist_ok=True,parents=True)
        run=cli(["run.py","infer","--artifacts",read(receipt)["path"],"--input",source/group/"tasks.jsonl","--out",dest],receipt)
        assert run["errors"]==run["missing"]==0
        return dict(outputs=str(dest),trace=run["trace"])
    base=work/"trust/build.json"
    save(base.with_name("config.json"),{})
    save(base,cli(["run.py","build","--rules",source/"rules.jsonl","--config",base.with_name("config.json"),"--out",work/"artifacts"]))
    original=hashes(work/"artifacts")
    frozen=hashes(source)
    save(out/"冻结.json",frozen)
    groups=["repair","protection"]
    baseline={g:infer(base,g,out/"基线"/(g+".jsonl")) for g in groups}
    registrations={}
    for scope in ["narrow","wide"]:
        feedback=read(source/(scope+".json"))
        feedback["base_artifact_sha256"]=read(base)["root_sha256"]
        packet=out/(scope+"-feedback.json")
        save(packet,feedback)
        candidate=cli(["run.py","iterate","--base",work/"artifacts","--feedback",packet,"--input",source/"repair/tasks.jsonl","--out",work/scope],base)
        save(out/(scope+"-iterate.json"),candidate)
        assert candidate["action"]=="changed" and candidate["root_sha256"]!=feedback["base_artifact_sha256"]
        spec=dict(baseline_receipt=str(base),candidate_receipt=candidate["receipt"])
        for group in groups:
            cand=infer(candidate["receipt"],group,out/scope/(group+".jsonl"))
            spec[group]=dict(inputs=str(source/group/"tasks.jsonl"),references=str(source/(group+"-refs.jsonl")),baseline=baseline[group],candidate=cand)
        path=out/(scope+"-gate.json")
        save(path,spec)
        registrations[scope]=cli(["evaluation/register_release.py",path])["release_id"]
    with socket.socket() as s:
        s.bind(("127.0.0.1",0))
        port=s.getsockname()[1]
    origin=f"http://127.0.0.1:{port}"
    with (out/"工作台.log").open("wb") as log:
        p=subprocess.Popen([py,"-B","-X","utf8",work/"workbench.py","--port",str(port),"--no-browser"],cwd=work,env=env,stdout=log,stderr=subprocess.STDOUT)
    try:
        for _ in range(150):
            if p.poll() is not None:raise RuntimeError("工作台退出")
            if (origin+"\n").encode() in (out/"工作台.log").read_bytes().replace(b"\r\n",b"\n"):break
            time.sleep(.1)
        else:raise RuntimeError("未在指定端口启动")
        def api(path,data=None):
            req=Request(origin+"/api/releases"+path,headers={"Origin":origin,"Content-Type":"application/json"},data=json.dumps(data).encode() if data else None)
            with urlopen(req,timeout=120) as response:return json.load(response)
        releases={r["id"]:r for r in api("")["items"]}
        def select(scope,target,rev):
            return api("/"+registrations[scope]+"/select",dict(target=target,revision=rev))
        from urllib.error import HTTPError
        wide=releases[registrations["wide"]]
        blocked=wide_active=None
        if wide["gate"]["eligible"]:
            wide_active=select("wide","candidate",wide["revision"])
            assert wide_active["active"]=="candidate"
            select("wide","baseline",wide_active["revision"])
        else:
            try:select("wide","candidate",wide["revision"])
            except HTTPError as err:
                blocked=dict(status=err.code,detail=json.load(err))
                assert err.code==409,blocked
            else:raise AssertionError("保护门槛未阻止激活")
        good=releases[registrations["narrow"]]
        active=select("narrow","candidate",good["revision"])
        back=select("narrow","baseline",active["revision"])
        assert active["active"]=="candidate" and back["active"]=="baseline" and back["baseline"]==read(base)["root_sha256"]
        (out/"回滚后").mkdir()
        for g in groups:
            dest=out/"回滚后"/(g+".jsonl")
            run=cli(["-m","app.product_releases","infer","--release",registrations["narrow"],"--input",source/g/"tasks.jsonl","--out",dest],backend=True)
            assert read(run["trace"])["root_sha256"]==back["baseline"]
            before=rows(baseline[g]["outputs"])
            after=rows(dest)
            def semantic(row):return {k:v for k,v in row.items() if k not in {"latency_ms","trace_id"}}
            assert [semantic(r) for r in before]==[semantic(r) for r in after]
        rebuilt=cli(["run.py","build","--rules",source/"rules.jsonl","--config",base.with_name("config.json"),"--out",out/"旧版重建"])
        save(out/"旧版重建收据.json",rebuilt)
        assert rebuilt["root_sha256"]==back["baseline"]
        assert original==hashes(work/"artifacts")==hashes(out/"旧版重建") and frozen==hashes(source)
        save(out/"验收.json",dict(baseline=read(base)["root_sha256"],registered=releases,blocked=blocked,wide_active=wide_active,active=active,rollback=back,baseline_files=len(original)))
    finally:
        p.terminate();p.wait(15)
    print(out/"验收.json")

if __name__=="__main__":main()



