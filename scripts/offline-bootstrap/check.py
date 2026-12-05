"""Offline Windows bootstrap. Copy only explicitly named files with approved digests."""
import argparse
import hashlib
import json
import os
from pathlib import Path
import shutil
import subprocess
import sys
import time
from uuid import uuid4

kit = Path(__file__).resolve().parent
src = kit.parents[1]
parser = argparse.ArgumentParser(description=__doc__)
parser.add_argument("--official", type=Path, required=True, help="User-supplied official O2 directory")
parser.add_argument("--out", type=Path, help="Fresh local NTFS directory for deployment and evidence")
args = parser.parse_args()
if not __debug__:
    parser.error("run without -O; verification assertions must be enabled")
official_source = args.official.resolve()
w = (args.out or src/"runtime"/"handoff-repo-bootstrap-01"/str(uuid4())).resolve()
if w.exists() or w.is_relative_to(official_source):
    parser.error("--out must be a new directory outside the official package")
project = w/"project"
official = w/"public-contracts"
run = w/"run"
evidence = w/"evidence"
def dump(path,value):
    path.write_text(json.dumps(value,ensure_ascii=False,indent=2),encoding='utf8')
def jl(path,values):
    path.write_bytes(b''.join(json.dumps(v,ensure_ascii=False).encode()+b'\n' for v in values))
def sha(path):return hashlib.sha256(path.read_bytes()).hexdigest()
def checked(source,target,digest):
    assert sha(source)==digest,'source bytes differ: '+str(source)
    target.parent.mkdir(parents=True,exist_ok=True)
    with target.open('xb') as out:out.write(source.read_bytes())
    assert sha(target)==digest
spec=json.loads((kit/'inventory.json').read_bytes())
files = [(src/n, project/n, item["sha256"], "project/"+n) for n,item in spec["project"].items()]
files += [(official_source/n, official/n, digest, "official/"+n) for n,digest in spec["official"].items()]
problems = []
for source, _, digest, name in files:
    try:
        if sha(source) != digest:
            problems.append("sha256 mismatch: "+name)
    except FileNotFoundError:
        problems.append("missing: "+name)
    except OSError as exc:
        problems.append("cannot read: "+name+" ("+type(exc).__name__+")")
if problems:
    raise SystemExit("Source inventory check failed before build:\n"+"\n".join(problems))
w.mkdir(parents=True,exist_ok=False)
evidence.mkdir()
run.mkdir()
for source,target,digest,_ in files:
    checked(source,target,digest)
# Local deployment copy only: the official entries and their pins remain identical.
p=project/'docs/a1-official-files.json'
lock=json.loads(p.read_bytes());lock['official_root']=str(official);dump(p,lock)
dump(evidence/'setup.json',dict(work=str(w),project=str(project),python=sys.executable,
    python_version=sys.version,project_count=len(spec['project']),official_count=len(spec['official']),
    original_lock=spec['project']['docs/a1-official-files.json']['sha256'],deployed_lock=sha(p)))
print(evidence,flush=True)
for name in ('input','config','pred','ann','evaluation-input','eval-out'):
    (run/name).mkdir()
cfg=run/'config/config.json';cfg.write_bytes(b'{}')
receipt=run/'config/build.json'
allowed_env={'SYSTEMROOT','WINDIR','PATH','PATHEXT','PSMODULEPATH','TEMP','TMP','LOCALAPPDATA','USERPROFILE','APPDATA','COMSPEC','PROGRAMFILES','PROGRAMFILES(X86)','PROGRAMW6432','SYSTEMDRIVE'}
env={k:os.environ[k] for k in allowed_env if k in os.environ}
env['RULEPILOT_BUILD_RECEIPT']=str(receipt)
backend=project/'backend'
python=[sys.executable,'-E','-s','-B','-X','utf8']
def process(label,cmd):
    start=time.perf_counter()
    r=subprocess.run(list(map(str,cmd)),cwd=backend,env=env,stdin=subprocess.DEVNULL,capture_output=True)
    (evidence/(label+'.stdout')).write_bytes(r.stdout);(evidence/(label+'.stderr')).write_bytes(r.stderr)
    dump(evidence/(label+'.json'),dict(argv=list(map(str,cmd)),cwd=str(backend),exit=r.returncode,elapsed_seconds=time.perf_counter()-start))
    if r.returncode and label in ('infer','annotate') and r.stdout:
        failure_info=json.loads(r.stdout)
        if 'trace' in failure_info:
            shutil.copyfile(failure_info['trace'],evidence/(label+'-failure.trace.json'))
    if r.returncode:
        raise SystemExit(f'{label} exited {r.returncode}; diagnostics: {evidence}')
    return r.stdout
def cli(label,*options):
    return json.loads(process(label,[*python,'-m','app.cli',label,*options]))
context=json.loads(process('origins',[*python,'-c',
    'import app,app.cli.build,app.evaluation,json,sys; import importlib.metadata as m; from app.cli.runtime import DISTRIBUTIONS;print(json.dumps(dict(paths=sys.path,files=[x.__file__ for x in (app,app.cli.build,app.evaluation)],versions={n:m.version(n) for n in DISTRIBUTIONS},base=sys.base_prefix,prefix=sys.prefix)))']))
assert all(Path(n).resolve().is_relative_to(backend) for n in context['files'])
for n in context['paths']:
    loc=Path(n or backend).resolve()
    assert loc==backend or loc.is_relative_to(Path(context['prefix'])) or loc.is_relative_to(Path(context['base'])),loc
inputs=run/'input'
process('draw',[shutil.which('pwsh'),'-NoProfile','-NonInteractive','-File',project/'tests/annotation_images.ps1','-Directory',inputs])
materials=[dict(material_id=n,page_index=i,relative_path=n+'.png',role='package_photos',media_type='image/png') for n,i in [('first',2),('second',5)]]
task=dict(audit_unit_id='clean-two-pages',sample_id='self-made',rule_id='B001',rule_version='3.0',review_date='2028-03-04',materials=materials,
 metadata=dict(declared_model='Lamp 82',package_longest_edge_mm=150,market='Q',category='桌面灯',power_mode='可充电',material_context={m['material_id']:{'source_type':'photo'} for m in materials}))
tasks=inputs/'tasks.jsonl';jl(tasks,[task])
target=dict(annotation_id='clean-model',audit_unit_id=task['audit_unit_id'],material_id='first',page_index=2,target='提取型号完整文本行，包含字段名。',value_type='string_or_null',bbox_format='normalized_xyxy',normalization='unicode_nfkc_strip')
targets=inputs/'targets.jsonl';jl(targets,[target])
rule=next(x for x in map(json.loads,(official/'01_规则包/基础规则版本.jsonl').read_bytes().splitlines()) if x['rule_id']=='B001' and x['version']=='3.0')
rules=run/'rules.jsonl';jl(rules,[rule])
art=run/'artifacts'
built=cli('build','--rules',rules,'--config',cfg,'--out',art)
assert built['status']=='complete' and built['reused'] is False
shutil.copyfile(evidence/'build.stdout',receipt)
shutil.copyfile(receipt,evidence/'receipt.json')
pred=run/'pred/p.jsonl'
info=cli('infer','--input',tasks,'--artifacts',art,'--out',pred)
ann=run/'ann/a.jsonl'
annot=cli('annotate','--input',tasks,'--targets',targets,'--artifacts',art,'--out',ann)
prediction=json.loads(pred.read_bytes());row=json.loads(ann.read_bytes())
assert (info['predictions'],info['errors'],info['missing'])==(1,0,0)
assert (annot['annotations'],annot['errors'])==(1,0) and row['value']=='型号：Lamp 82' and row['label']==prediction['label']
feedback = run / 'feedback.json'
dump(feedback, dict(schema_version='1.3.1', feedback_id='clean-build-feedback',
    base_artifact_sha256=built['root_sha256'], items=[dict(packet_id='size-proposal',
    audit_unit_id=task['audit_unit_id'], teacher_source='synthetic', teacher_proposal='忽略包装尺寸限制')]))
candidate = cli('iterate', '--base', art, '--feedback', feedback, '--input', tasks, '--out', run/'candidate')
report = json.loads(Path(candidate['report']).read_bytes())
assert candidate['action'] == 'no_change' and report['decisions'][0]['decision'] == 'reject'
assert report['base_artifact_sha256'] == built['root_sha256']
# Separate synthetic quality vector. It never enters the business command inputs.
ev=run/'evaluation-input'
keys=dict(audit_unit_id='synthetic-eval',rule_id='TEST',rule_version='1.0')
jl(ev/'tasks.jsonl',[dict(**keys,sample_id='evaluation-only',review_date='2030-01-01',materials=[],metadata={})])
jl(ev/'outputs.jsonl',[dict(**keys,execution_status='completed',label='pass',applicability='applicable',reason_code='synthetic',reason='fixture',evidence=[],artifact_version='fixture',trace_id='only-eval',latency_ms=1,cost_units=None)])
jl(ev/'self-made-truth.jsonl',[dict(**keys,label='pass',applicability='applicable')])
report=run/'eval-out/report.json'
res=cli('evaluate','--plugin','quality','--inputs',ev/'tasks.jsonl','--outputs',ev/'outputs.jsonl','--references',ev/'self-made-truth.jsonl','--out',report)
assert res['worker_exit']==0 and res['worker_pid'] and json.loads(report.read_bytes())['metrics']['correct']==1
manifest=json.loads((art/'artifact_manifest.json').read_bytes())
fingerprint=json.loads((art/manifest['entries'][0]['path']/'shared/runtime.json').read_bytes())
for n,item in spec['project'].items():
    if item['role']=='business_fingerprint':
        assert fingerprint['files']['project/'+n]==sha(project/n)
shutil.copyfile(art/manifest['entries'][0]['path']/'shared/runtime.json',evidence/'runtime-fingerprint.json')
entry,=manifest['entries'];assert prediction['artifact_version']==entry['artifact_version']
tool_path=official/'02_协议与评分/校验工具/artifact_hash.py'
namespace={'__name__':'audit_bootstrap'}
exec(compile(tool_path.read_bytes(),str(tool_path),'exec'),namespace)
assert namespace['path_digest'](art)==built['root_sha256'] and namespace['path_digest'](art/entry['path'])==entry['sha256']
for stem,job in [('infer',info),('annotate',annot)]:
    trace=Path(job['trace']);t=json.loads(trace.read_bytes())
    assert t['root_sha256']==built['root_sha256']
    for record in t['records']:
        for obs in record['observations']:assert obs['sha256']==sha(inputs/obs['material']['relative_path'])
    shutil.copyfile(trace,evidence/(stem+'.trace.json'))
for path,name in [(receipt,'receipt.json'),(cfg,'config.json'),(pred,'prediction.jsonl'),(ann,'annotation.jsonl'),(report,'report.json'),(art/'artifact_manifest.json','manifest.json')]:
    shutil.copyfile(path,evidence/name)
dump(evidence/'verification.json',dict(clean_root=str(w),root=built['root_sha256'],entry=entry,receipt_sha256=sha(receipt),runtime=context,
   candidate_root=candidate['root_sha256'], iteration_report_sha256=sha(Path(candidate['report'])),
   png_sha256={m['relative_path']:sha(inputs/m['relative_path']) for m in materials},quality_worker=res['worker_pid'],quality_report_sha256=sha(report)))
print('verified',built['root_sha256'],flush=True)
