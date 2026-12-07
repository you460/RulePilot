from pathlib import Path
import json,subprocess,hashlib,shutil,os
w=Path(__file__).resolve().parent
import argparse,tempfile
parser=argparse.ArgumentParser(description='在发行配置上复现同一条反馈')
parser.add_argument('--install',type=Path,required=True)
s=parser.parse_args().install.resolve()
out=Path(tempfile.mkdtemp(prefix='发行反馈-',dir=s.parent))
t=out/'trust'
t.mkdir()
for name in ['config.json','build.json']:shutil.copyfile(s/'work/trust'/name,t/name)
def digest(p):return hashlib.sha256(p.read_bytes()).hexdigest()
def manifest(root):return {p.relative_to(root).as_posix():digest(p) for p in root.rglob('*') if p.is_file()}
base=s/'work/artifacts'
before=manifest(base)
ref=json.loads((t/'build.json').read_bytes())
f=w/'遮挡保护样例'
packet=json.loads((f/'narrow.json').read_bytes())
packet['base_artifact_sha256']=ref['root_sha256']
feedback=out/'feedback.json'
feedback.write_text(json.dumps(packet,ensure_ascii=False),'utf8')
env={k:v for k,v in os.environ.items() if not k.startswith('RULEPILOT_') and k!='DASHSCOPE_API_KEY'}
env['RULEPILOT_BUILD_RECEIPT']=str(t/'build.json')
run=subprocess.run([s/'env/Scripts/python.exe','-B','-X','utf8',s/'work/run.py','iterate','--base',base,'--input',f/'repair/tasks.jsonl','--feedback',feedback,'--out',out/'candidate'],env=env,stdout=subprocess.PIPE,check=True)
(out/'iterate.json').write_bytes(run.stdout)
assert before==manifest(base)
print(out, json.loads(run.stdout)['action'],len(before))


