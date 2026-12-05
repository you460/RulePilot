"""Real PNGs through the shared build, infer and annotate commands. All data are synthetic."""
import hashlib
import json
import os
from pathlib import Path
import shutil
import subprocess
import sys
import time
from uuid import uuid4

from test_cli_annotate import fixture_inputs, validate_row
from test_b001_evidence import ROOT, official_root, validate_semantics

def rows(p):return list(map(json.loads,p.read_bytes().splitlines()))
def save(p,data):p.write_text(json.dumps(data,ensure_ascii=False,indent=2),encoding='utf8')
def lines(p,data):p.write_bytes(b''.join(json.dumps(row,ensure_ascii=False).encode()+b'\n' for row in data))
def sha(p):return hashlib.sha256(p.read_bytes()).hexdigest()
def cli(work,name,args,code):
    receipt=work/"trust/build.json"
    w=work
    env=os.environ.copy();env.pop('PYTHONPATH',None);env['RULEPILOT_BUILD_RECEIPT']=str(receipt)
    cmd=[sys.executable,'-B','-m','app.cli',*map(str,args)]
    start=time.perf_counter()
    p=subprocess.run(cmd,capture_output=True,cwd=ROOT/'backend',env=env)
    (w/(name+'.stdout')).write_bytes(p.stdout);(w/(name+'.stderr')).write_bytes(p.stderr)
    save(w/(name+'.command.json'),dict(argv=cmd,exit=p.returncode,seconds=time.perf_counter()-start))
    print(name,p.returncode,p.stdout.decode()[:350],flush=True)
    assert p.returncode==code,p.stderr
    return json.loads(p.stdout)
def test_matrix_annotation_batch(tmp_path):
    w=tmp_path
    inputs=w/'inputs'
    receipt=w/'trust/build.json'
    for p in (w/'trust',w/'infer',w/'annotations'):p.mkdir()
    b,bt_list=fixture_inputs(w)
    bt=bt_list[0]
    subprocess.run([shutil.which('pwsh'),'-NoProfile','-File',str(Path(__file__).with_name('annotation_matrix_images.ps1')),'-Directory',str(inputs)],check=True)
    tasks=[b];targets=[bt];expected={}
    for scenario,pages in [('plain',['plain']),('reordered',['reordered']),('covered',['covered']),('alternate',['alternate']),('multiple',['plain','reordered']),('reverse',['reverse']),('conflict',['conflict'])]:
        materials=[dict(material_id=uuid4().hex,page_index=2+3*i,role='certificate_pages',relative_path=n+'.png',media_type='image/png') for i,n in enumerate(pages)]
        task=dict(audit_unit_id=uuid4().hex,sample_id=uuid4().hex,rule_id='R050',rule_version='3.0',review_date='2026-01-01',
                  materials=materials,metadata=dict(declared_components=[dict(component_id='A2',model='K82'),dict(component_id='B7',model='R73')],
                  material_context={m['material_id']:dict(document_id='self-made') for m in materials}))
        tasks.append(task)
        m=materials[-1]
        for model in ('K82','R73'):
            key=scenario+'-'+model
            # In the covered page the opaque rectangle is at B7 / R73.
            row='B7' if scenario=='covered' else 'A2'
            rev=pages[-1]=='reordered'
            rr=(row=='B7')^rev;cc=(model=='R73')^rev
            px=[622 if cc else 242,457 if rr else 277,1002 if cc else 620,635 if rr else 455]
            val=('一条对应记录' if rr==cc else '没有对应记录' if scenario=='alternate' else '无记录')
            if scenario=='covered' and rr and cc:val=None
            t=dict(bt,annotation_id=key,audit_unit_id=task['audit_unit_id'],material_id=m['material_id'],page_index=m['page_index'],
                   target=f'提取矩阵中行标「{row}」、列标「{model}」对应单元格的图例状态文字。')
            targets.append(t)
            if scenario not in ('reverse','conflict'):
                expected[key]=dict(px=px,value=val)
        if scenario=='plain':
            targets.extend([dict(t,annotation_id='no-axis',target=t['target'].replace('R73','Z99')),
                            dict(t,annotation_id='no-row',target=t['target'].replace('A2','Q99')),
                            dict(t,annotation_id='wrong-page',page_index=9)])
    src=inputs/'tasks.jsonl';tar=inputs/'targets.jsonl'
    lines(src,tasks);lines(tar,targets);save(w/'expected.json',expected)
    cfg=w/'trust/config.json';cfg.write_bytes(b'{}')
    rules=official_root()/'01_规则包'
    rulefile=w/'rules.jsonl'
    lines(rulefile,[r for filename in ('基础规则版本.jsonl','进阶规则60条.jsonl') for r in rows(rules/filename)
                    if (r['rule_id']=='B001' or r['rule_id'] in ('R050','R060') and r['version']=='3.0')])
    art=w/'build'
    built=cli(w,'build',['build','--rules',rulefile,'--config',cfg,'--out',art],0)
    shutil.copyfile(w/'build.stdout',receipt)
    out=w/'infer/predictions.jsonl'
    cli(w,'infer',['infer','--input',src,'--artifacts',art,'--out',out],0)
    dest=w/'annotations/rows.jsonl'
    summary=cli(w,'annotate',['annotate','--input',src,'--artifacts',art,'--targets',tar,'--out',dest],1)
    ann=rows(dest);trace=json.loads(Path(summary['trace']).read_bytes())
    audits={r['audit_unit_id']:r for r in rows(out)}
    records={r['audit_unit_id']:r for r in trace['records']}
    manifest=json.loads((art/'artifact_manifest.json').read_bytes())
    versions={(e['rule_id'],e['rule_version']):e['artifact_version'] for e in manifest['entries']}
    by_target={t['annotation_id']:t for t in targets}
    by_task={t['audit_unit_id']:t for t in tasks}
    assert len(ann)==len(expected)+1 and len({r['annotation_id'] for r in ann})==len(ann)
    assert {f['annotation_id']:f['error'] for f in trace['target_failures']}=={
        'no-axis':'matrix_cell_not_found','no-row':'matrix_cell_not_found','wrong-page':'target_material_page_not_found',
        **{'reverse-'+k:'matrix_legend_or_axes_unconfirmed' for k in ('R73','K82')},
        **{'conflict-'+k:'matrix_legend_unconfirmed' for k in ('R73','K82')}}
    measure=[]
    for a in ann:
        key=a['annotation_id'];uid=a['audit_unit_id'];t=by_task[uid];pred=records[uid]['prediction']
        validate_row(a,t,by_target[key])
        validate_semantics('output',pred,task=t,expected_artifact_version=versions[t['rule_id'],t['rule_version']])
        assert a['label']==pred['label']==audits[uid]['label']
        assert pred['artifact_version']==audits[uid]['artifact_version']
        if key==bt['annotation_id']:
            assert a['value']=='型号：Lamp 82'
            continue
        e=expected[key];assert a['value']==e['value'] and a['status']==('value' if e['value'] is not None else 'unreadable'),(a,e)
        box=[n/(1120 if i%2==0 else 810) for i,n in enumerate(e['px'])];b2=a['bbox']
        inter=max(0,min(box[2],b2[2])-max(box[0],b2[0]))*max(0,min(box[3],b2[3])-max(box[1],b2[1]))
        area=lambda b:(b[2]-b[0])*(b[3]-b[1])
        iou=inter/(area(box)+area(b2)-inter)
        assert iou>=.5
        measure.append(dict(annotation=a,known_px=e['px'],iou=iou,artifact_version=pred['artifact_version']))
    save(w/'verification.json',dict(receipt_sha256=sha(receipt),root=built['root_sha256'],
                                   versions=manifest['entries'],failures=trace['target_failures'],measurements=measure))
