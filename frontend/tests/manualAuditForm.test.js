import test from 'node:test';
import assert from 'node:assert/strict';
import { createApi, ApiError } from '../src/api.js';
import { emptyDraft, blankRecord, addMaterial, addRecord, validatePayload, validDate, safeRelative, codePoints, numericInput, createSubmission, metadataFields, sourceFields } from '../src/manualAuditForm.js';

globalThis.fetch = () => { throw new Error('Real fetch forbidden'); };
export function fixture() {
  const d = addMaterial(emptyDraft());
  Object.assign(d.task, { audit_unit_id: 'unit', sample_id: 'sample', rule_version: '3.0', review_date: '2028-02-29' });
  Object.assign(d.task.materials[0], { material_id: 'm', role: '自由角色', relative_path: '图片/页面.png', media_type: 'image/png', page_index: 1 });
  Object.assign(d.facts.materials[0], { source: { material_id: 'm', page_index: 1 }, access: 'ok', content_kind: 'package', source_type: 'photo', inspection: 'complete' });
  for (const kind of ['labels', 'certificates']) {
    const r = blankRecord(kind);
    Object.assign(r, { record_id: kind, sources: [{ material_id: 'm', page_index: 1 }], scope_complete: false, voided: 'unknown', material_number: { status: 'unreadable', value: null } });
    if (kind === 'labels') Object.assign(r, { model: { status: 'unknown', value: null }, carrier: 'unknown', printed_or_pasted: false, attachment: 'unknown', connection_visible: null });
    else Object.assign(r, { covered_models_status: 'unknown', covered_models: null, start_date: { status: 'unknown', value: null }, end_date: { status: 'absent', value: null } });
    d.facts[kind].push(r);
  }
  return d;
}
const ok = d => assert.deepEqual(validatePayload(d).errors, {});
const bad = (d, path) => assert.ok(validatePayload(d).errors[path], JSON.stringify(validatePayload(d).errors));
const paths = [
  ...['audit_unit_id','sample_id','rule_id','rule_version','review_date','metadata','materials'].map(k => ['task', k]),
  ...['materials','labels','certificates'].map(k => ['facts', k]),
  ...['material_id','role','relative_path','media_type','page_index'].map(k => ['task','materials',0,k]),
  ...['source','access','content_kind','source_type','inspection'].map(k => ['facts','materials',0,k]),
  ...['material_id','page_index'].map(k => ['facts','materials',0,'source',k]),
  ...['labels','certificates'].flatMap(kind => ['record_id','sources','scope_complete','voided','material_number'].map(k => ['facts',kind,0,k])),
  ...['model','carrier','printed_or_pasted','attachment','connection_visible'].map(k => ['facts','labels',0,k]),
  ...['covered_models_status','covered_models','start_date','end_date'].map(k => ['facts','certificates',0,k]),
  ...['status','value'].map(k => ['facts','labels',0,'model',k]),
];
test('complete synthetic payload and empty evidence arrays are structurally valid', () => {
  ok(fixture()); const d=fixture(); d.task.materials=[];d.facts={materials:[],labels:[],certificates:[]};ok(d);
});
for (const path of paths) test('required: ' + path.join('.'), () => {
  const d=fixture(); let parent=d; for(const k of path.slice(0,-1)) parent=parent[k]; delete parent[path.at(-1)];
  const expected = path.reduce((s, k) => typeof k === 'number' ? `${s}[${k}]` : s ? `${s}.${k}` : k, '');
  bad(d, expected);
});
test('Unicode code point bounds; identifiers remain unchanged', () => {
  const d=fixture();d.task.audit_unit_id='😀'.repeat(256);ok(d);assert.equal(codePoints(d.task.audit_unit_id),256);
  d.task.audit_unit_id+='😀';bad(d,'task.audit_unit_id');d.task.audit_unit_id='  Ａa  ';ok(d);assert.equal(d.task.audit_unit_id,'  Ａa  ');
  d.task.audit_unit_id='\u0085\u001c';bad(d,'task.audit_unit_id');
});
for (const target of ['task','material','facts','record','source','text','envelope']) test('exact object keys: '+target,()=>{
  const d=fixture();const v={task:d.task,material:d.task.materials[0],facts:d.facts,record:d.facts.labels[0],source:d.facts.labels[0].sources[0],text:d.facts.labels[0].model,envelope:d}[target];v.extra='no';assert.ok(Object.keys(validatePayload(d).errors).length);
  const base={task:'task',material:'task.materials[0]',facts:'facts',record:'facts.labels[0]',source:'facts.labels[0].sources[0]',text:'facts.labels[0].model',envelope:''}[target];
  bad(d,base ? base+'.extra' : 'extra');
});
for (const x of ['../a','a/../b','./a','a/./b','a//b','a/','/a','C:a','C:/a','\\\\server\\a','a\\b','a:stream','a\0b','','  ','x'.repeat(4097)]) test('reject relative path '+JSON.stringify(x.slice(0,30)),()=>assert.equal(safeRelative(x),false));
test('relative path keeps legitimate Unicode and does not invent device-name policy',()=>{
  for(const x of ['目录/证 明.png','a'.repeat(4096),'NUL','name.'])assert.equal(safeRelative(x),true);
});
test('path satisfies both Schema leading-dot rule and official semantic restrictions',()=>{
  assert.equal(safeRelative('\nimage.png'),false);assert.equal(safeRelative('a\nb.png'),true);
});
for(const x of ['image/png','image/jpeg','application/pdf'])test('media '+x,()=>{const d=fixture();d.task.materials[0].media_type=x;ok(d);});
test('media and free role bounds',()=>{const d=fixture();d.task.materials[0].media_type='image/webp';bad(d,'task.materials[0].media_type');d.task.materials[0].media_type='image/png';d.task.materials[0].role='😀'.repeat(128);ok(d);d.task.materials[0].role+='x';bad(d,'task.materials[0].role');});
for(const x of [0,-1,1.5,true,'1','',null,Infinity])test('strict page '+String(x),()=>{const d=fixture();d.task.materials[0].page_index=x;bad(d,'task.materials[0].page_index');});
test('material identity uniqueness and exact observed set',()=>{const d=fixture();d.task.materials.push({...d.task.materials[0],page_index:2});bad(d,'task.materials[1].material_id');const e=fixture();e.facts.materials[0].source.page_index=2;bad(e,'facts.materials');});
for(const status of ['value','absent','unreadable','unknown'])test('TextFact '+status,()=>{
  const d=fixture();d.facts.labels[0].model={status,value:status==='value'?'O0-I1':null};ok(d);
  d.facts.labels[0].model.value=status==='value'?'  ':'GUESS';bad(d,'facts.labels[0].model.value');
});
for(const b of [[0,0,1,1],[.1,.2,.3,.4]])test('valid bbox '+b,()=>{const d=fixture();d.facts.labels[0].sources[0].bbox=b;ok(d);});
for(const b of [[0,0,0,1],[-1,0,1,1],[0,0,2,1],[0,1,1,0],[0,0,1],[0,0,'1',1],[0,0,NaN,1]])test('invalid bbox '+b,()=>{const d=fixture();d.facts.labels[0].sources[0].bbox=b;bad(d,'facts.labels[0].sources[0].bbox');});
test('optional null versus omitted; false survives; invalid required null',()=>{
  const d=fixture();delete d.facts.labels[0].connection_source;delete d.facts.labels[0].field_sources;ok(d);
  assert.equal(d.facts.labels[0].printed_or_pasted,false);assert.equal(d.facts.labels[0].scope_complete,false);
  d.facts.labels[0].scope_complete=null;bad(d,'facts.labels[0].scope_complete');d.facts.labels[0].scope_complete=false;d.facts.labels[0].field_sources=null;bad(d,'facts.labels[0].field_sources');
});
test('cross-kind record IDs must be unique',()=>{const d=fixture();d.facts.certificates[0].record_id=d.facts.labels[0].record_id;bad(d,'facts.certificates[0].record_id');});
test('field and connection sources use record pages, keep their own bbox',()=>{
  const d=fixture(),r=d.facts.labels[0];r.sources[0].bbox=[0,0,.2,.2];r.connection_source={material_id:'m',page_index:1,bbox:[.6,.6,1,1]};r.field_sources={attachment:[{material_id:'m',page_index:1}]};ok(d);
  r.connection_source.page_index=2;bad(d,'facts.labels[0].connection_source');r.connection_source.page_index=1;r.field_sources.attachment[0].material_id='other';bad(d,'facts.labels[0].field_sources.attachment[0]');
});
test('foreign record page and absent Source are rejected',()=>{const d=fixture();d.facts.labels[0].sources[0].material_id='other';bad(d,'facts.labels[0].sources[0]');d.facts.labels[0].sources=[];bad(d,'facts.labels[0].sources');});
for(const mode of ['empty','many','badKey','tooManyKeys'])test('field_sources constraint '+mode,()=>{
  const d=fixture(),r=d.facts.labels[0];
  if(mode==='empty')r.field_sources={model:[]};
  if(mode==='many')r.field_sources={model:Array(65).fill(r.sources[0])};
  if(mode==='badKey')r.field_sources={'model.value':r.sources};
  if(mode==='tooManyKeys')r.field_sources=Object.fromEntries(Array.from({length:17},(_,i)=>['x'+i,r.sources]));
  assert.ok(Object.keys(validatePayload(d).errors).length);
  const suffix={empty:'.model',many:'.model',badKey:'.model.value',tooManyKeys:''}[mode];
  bad(d,'facts.labels[0].field_sources'+suffix);
});
function budget() {
  const d=fixture();d.task.materials=Array.from({length:100},(_,i)=>({...d.task.materials[0],material_id:'m'+i}));
  d.facts.materials=d.task.materials.map(m=>({...d.facts.materials[0],source:{material_id:m.material_id,page_index:1}}));
  d.facts.certificates=[];const r=d.facts.labels[0];
  d.facts.labels=Array.from({length:20},(_,i)=>({...structuredClone(r),record_id:'L'+i,sources:Array.from({length:35},()=>({material_id:'m0',page_index:1}))}));return d;
}
test('800 occurrences accepted, no dedup; materials 100/101',()=>{const d=budget();ok(d);assert.equal(validatePayload(d).references,800);d.facts.materials.push(structuredClone(d.facts.materials[0]));bad(d,'facts.materials');});
for(const k of ['sources','field_sources','connection_source'])test('801 via '+k,()=>{
  const d=budget(),r=d.facts.labels[0],s={material_id:'m0',page_index:1};
  if(k==='sources')r.sources.push(s);else if(k==='field_sources')r.field_sources={model:[s]};else r.connection_source=s;
  assert.equal(validatePayload(d).references,801);bad(d,'facts');
});
test('one Source in four positions counts four occurrences',()=>{const d=fixture(),s=d.facts.materials[0].source;d.facts.certificates=[];d.facts.labels[0].sources=[s];d.facts.labels[0].field_sources={model:[s]};d.facts.labels[0].connection_source=s;ok(d);assert.equal(validatePayload(d).references,4);});
for(const k of ['access','content_kind','source_type','inspection'])test('material enum '+k,()=>{const d=fixture();d.facts.materials[0][k]='not-allowed';bad(d,`facts.materials[0].${k}`);});
for(const k of ['voided','carrier','attachment','printed_or_pasted','connection_visible'])test('label field '+k,()=>{const d=fixture();d.facts.labels[0][k]='not-allowed';bad(d,`facts.labels[0].${k}`);});
test('coverage state/value combinations and no guessed date repair',()=>{
  const d=fixture(),r=d.facts.certificates[0];r.covered_models_status='value';r.covered_models=['O0-I1'];r.start_date={status:'value',value:'2027-02-30'};ok(d);assert.equal(r.start_date.value,'2027-02-30');
  for(const v of [null,[],[''],[false]]){r.covered_models=v;bad(d,'facts.certificates[0].covered_models');}
  r.covered_models=['x'];r.covered_models_status='absent';bad(d,'facts.certificates[0].covered_models');
});
test('metadata omit/null/value and context agreement',()=>{
  const d=fixture();ok(d);d.task.metadata={market:null,category:'',power_mode:'可充电',declared_model:' X ',package_longest_edge_mm:79,material_context:{m:{source_type:'photo'}}};ok(d);
  d.task.metadata.material_context.m.source_type='design';bad(d,'facts.materials[0].source_type');delete d.task.metadata.material_context;
  for(const v of [0,-1,true,'80',Infinity]){d.task.metadata.package_longest_edge_mm=v;bad(d,'task.metadata.package_longest_edge_mm');}
  d.task.metadata.package_longest_edge_mm=null;d.task.metadata.market=false;bad(d,'task.metadata.market');
});
test('versions and dates are explicit, no current-date fallback',()=>{
  const d=fixture();for(const v of ['3.0','3.1']){d.task.rule_version=v;ok(d);}d.task.rule_version='';bad(d,'task.rule_version');
  for(const v of ['2027-02-29','2028-13-01','0000-01-01','2028-2-01'])assert.equal(validDate(v),false);assert.equal(validDate('2028-02-29'),true);
  assert.equal(numericInput(''), '');assert.equal(numericInput('1.5'),1.5);assert.equal(numericInput('0x10'),'0x10');
});

const response = { audit_id:'returned-id',input_mode:'manual',task:{},facts:{} };
test('double click, unknown outcome and original retry: one F2 handle, one navigation',async()=>{
  const calls=[],routes=[];let keys=0,finish;
  const api=createApi({makeKey:()=>`k${++keys}`,fetchImpl:async(_,o)=>{calls.push(o.body);if(calls.length===1)return new Promise((_,reject)=>{finish=reject;});return {ok:true,status:200,text:async()=>JSON.stringify(response)};}});
  const c=createSubmission({api,navigate:r=>routes.push(r)}),d=fixture();const first=c.start(d);c.start(d);assert.equal(keys,1);
  finish(Error('offline'));await first;assert.equal(c.getState().status,'unknown');assert.equal(c.beginNew(),false);
  d.task.sample_id='changed';c.start(d);await c.retry();assert.equal(keys,1);assert.equal(calls[0],calls[1]);assert.equal(JSON.parse(calls[1]).task.sample_id,'sample');
  assert.deepEqual(routes,['#/audits/returned-id']);await c.retry();c.start(d);assert.equal(routes.length,1);
});
for(const status of [409,413,422,500,503])test('HTTP '+status+' not a business result',async()=>{
  let keys=0;const routes=[];const c=createSubmission({api:createApi({makeKey:()=>`key${++keys}`,fetchImpl:async()=>({ok:false,status,text:async()=>JSON.stringify({error:{code:'synthetic'}})})}),navigate:r=>routes.push(r)});
  await c.start(fixture());assert.equal(c.getState().status,status>=500?'unknown':'rejected');assert.deepEqual(routes,[]);assert.ok(c.getState().message.includes('synthetic'));
  if(status<500){assert.equal(c.beginNew(),true);const d=fixture();d.task.sample_id='new';await c.start(d);assert.equal(keys,2);}
});
test('invalid draft never prepares a request; dispose blocks late success',async()=>{
  let prepares=0,resolve,signal;const routes=[];
  const c=createSubmission({api:{prepareAudit(){prepares++;return {submit(o){signal=o.signal;return new Promise(r=>{resolve=r;});}};}},navigate:r=>routes.push(r)});
  c.start(emptyDraft());assert.equal(prepares,0);const pending=c.start(fixture());c.dispose();assert.equal(signal.aborted,true);resolve(response);await pending;assert.deepEqual(routes,[]);
});
test('timeout retains handle and never means backend cancellation',async()=>{
  let prepares=0,calls=0;const c=createSubmission({api:{prepareAudit(){prepares++;return {async submit(){calls++;throw new ApiError('timeout','timeout',{outcomeUnknown:true});}};}},navigate:()=>assert.fail('no navigation')});
  await c.start(fixture());assert.equal(c.getState().status,'unknown');assert.match(c.getState().message,/可能已创建/);await c.retry();assert.equal(prepares,1);assert.equal(calls,2);
});
test('navigation failure preserves creation success and never resubmits',async()=>{
  let prepares=0,navigations=0;const c=createSubmission({api:{prepareAudit(){prepares++;return {async submit(){return response;}};}},navigate(){navigations++;throw Error('navigation unavailable');}});
  await c.start(fixture());assert.equal(c.getState().status,'success');assert.equal(c.getState().target,'#/audits/returned-id');assert.equal(c.beginNew(),false);
  c.start(fixture());await c.retry();assert.equal(prepares,1);assert.equal(navigations,1);
});
test('late or invalid success cannot navigate to an invented ID',async()=>{
  const c=createSubmission({api:{prepareAudit(){return {async submit(){return {audit_id:'bad/id'};}};}},navigate:()=>assert.fail('invalid navigation')});
  await c.start(fixture());assert.equal(c.getState().status,'unknown');
});
test('3.0/3.1 and threshold sizes are passed through, never used to infer facts',()=>{
  for(const version of ['3.0','3.1'])for(const size of [79,80,99,100]){const d=fixture();d.task.rule_version=version;d.task.metadata.package_longest_edge_mm=size;const before=JSON.stringify(d);ok(d);assert.equal(JSON.stringify(d),before);}
});

// Second-round contract boundaries. Synthetic data only; no backend or official loader runs.
test('input_mode is explicitly required at its JSON field path',()=>{
  const d=fixture();delete d.input_mode;bad(d,'input_mode');
  assert.equal(Object.hasOwn(validatePayload(d).errors,'payload.input_mode'),false);
});
for(const value of [null,'','vision','MANUAL',false,0,{},[]])test('input_mode rejects '+JSON.stringify(value),()=>{
  const d=fixture();d.input_mode=value;bad(d,'input_mode');
});
test('explicit manual mode is accepted without rewriting the payload',()=>{const d=fixture(),before=JSON.stringify(d);ok(d);assert.equal(JSON.stringify(d),before);});
for(const [raw,expected] of [
  ['2028-02-29',true],['2027-02-29',false],['2028-02-30',false],
  [' 2028-02-29',false],['2028-02-29 ',false],['２０２８-０２-２９',false],
  ['',false],['2028-02-29\n',false],['2028-02-29\r',false],
  ['1900-02-29',false],['2000-02-29',true],['2100-02-29',false],
  ['0001-01-01',true],['0000-01-01',false],['2028-04-31',false],
  ['2028-12-31',true],[null,false],[20280229,false]
])test('raw calendar date '+JSON.stringify(raw),()=>{
  assert.equal(validDate(raw),expected);const d=fixture();d.task.review_date=raw;
  if(expected)ok(d);else bad(d,'task.review_date');assert.equal(d.task.review_date,raw);
});
for(const key of metadataFields.filter(k=>k!=='package_longest_edge_mm'))test('Metadata text contract: '+key,()=>{
  const d=fixture();delete d.task.metadata[key];ok(d);
  for(const value of [null,'','  ','unlisted value',' O0-I1 ','😀'.repeat(300)]){d.task.metadata[key]=value;ok(d);assert.equal(d.task.metadata[key],value);}
  for(const value of [false,1,[],{}]){d.task.metadata[key]=value;bad(d,'task.metadata.'+key);}
});
test('Metadata size contract: absent/null/finite positive; rejects coercion and non-finite',()=>{
  const d=fixture();ok(d);
  for(const v of [null,0.1,79,80,Number.MAX_VALUE]){d.task.metadata.package_longest_edge_mm=v;ok(d);}
  for(const v of [0,-1,NaN,Infinity,-Infinity,true,false,'80','',{},[]]){d.task.metadata.package_longest_edge_mm=v;bad(d,'task.metadata.package_longest_edge_mm');}
});
test('Metadata preserves extra fields per backend extra=ignore, not a frontend enum',()=>{
  const d=fixture();d.task.metadata={extra:{note:'保留原文',nested:[false,null]},market:'非枚举市场'};
  const before=JSON.stringify(d);ok(d);assert.equal(JSON.stringify(d),before);
});
for(const v of [null,[],false,''])test('Metadata must be an object '+JSON.stringify(v),()=>{const d=fixture();d.task.metadata=v;bad(d,'task.metadata');});
test('material_context structure and exact source_type agreement mirror _bind',()=>{
  const d=fixture();
  for(const v of [null,[],false,'']){d.task.metadata.material_context=v;bad(d,'task.metadata.material_context');}
  for(const v of [null,[],false,'']){d.task.metadata.material_context={m:v};bad(d,'task.metadata.material_context');}
  for(const v of ['photo','design','render','unknown']){
    d.facts.materials[0].source_type=v;d.task.metadata.material_context={m:{source_type:v,extra:'allowed'}};ok(d);
    for(const mismatch of [null,'unlisted',false]){d.task.metadata.material_context.m.source_type=mismatch;bad(d,'facts.materials[0].source_type');}
  }
  d.task.metadata.material_context={m:{},unreferenced:null};ok(d);
});
for(const separator of ['\n','\r','\r\n','\u2028','\u2029'])test('path terminator behavior '+JSON.stringify(separator),()=>{
  // Official A1's Python regex is prefix-matching; dot excludes LF only.
  for(const [path,expected] of [[separator+'a.png',separator!=='\n'],['a'+separator+'b.png',true],['a.png'+separator,true],[separator,false]]){
    assert.equal(safeRelative(path),expected,JSON.stringify(path));
    const d=fixture();d.task.materials[0].relative_path=path;
    if(expected)ok(d);else bad(d,'task.materials[0].relative_path');
    assert.equal(d.task.materials[0].relative_path,path);
  }
});
for(const path of ['/a','a/','a//b','a/./b','a/../b','.','..','a:b','a\\b','a\0b'])
test('path error is attached to relative_path '+JSON.stringify(path),()=>{const d=fixture();d.task.materials[0].relative_path=path;bad(d,'task.materials[0].relative_path');});
test('task.materials 100/101 independently of facts.materials bound',()=>{
  const d=budget();ok(d);assert.equal(d.task.materials.length,100);assert.equal(d.facts.materials.length,100);
  d.task.materials.push({...d.task.materials[0],material_id:'m100'});
  bad(d,'task.materials');assert.equal(d.facts.materials.length,100);
  assert.match(validatePayload(d).errors['task.materials'],/项数须为0～100/);
});
test('facts.materials 100/101 independently of task.materials bound',()=>{
  const d=budget();ok(d);d.facts.materials.push({...d.facts.materials[0],source:{material_id:'m0',page_index:2}});
  bad(d,'facts.materials');assert.equal(d.task.materials.length,100);
  assert.equal(validatePayload(d).errors['task.materials'],undefined);
  assert.match(validatePayload(d).errors['facts.materials'],/项数须为0～100/);
});
for(const edit of ['rename','repage','delete'])test('material edit leaves stale references visible: '+edit,()=>{
  const d=fixture(),r=d.facts.labels[0];r.field_sources={model:[r.sources[0]]};r.connection_source=r.sources[0];
  const before=JSON.stringify(r);
  if(edit==='delete'){d.task.materials=[];d.facts.materials=[];}
  else {const key=edit==='rename'?'material_id':'page_index',v=edit==='rename'?'new-id':2;d.task.materials[0][key]=v;d.facts.materials[0].source[key]=v;}
  for(const path of ['facts.labels[0].sources[0]','facts.labels[0].field_sources.model[0]','facts.labels[0].connection_source','facts.certificates[0].sources[0]'])bad(d,path);
  assert.equal(JSON.stringify(r),before);
});
for(const v of [0,-1,1.5,true,'1',null,Number.MAX_SAFE_INTEGER+1])
test('Source page strictly positive safe integer '+JSON.stringify(v),()=>{const d=fixture();d.facts.labels[0].sources[0].page_index=v;bad(d,'facts.labels[0].sources[0].page_index');});
test('Source material and page must match the same registered entry',()=>{
  const d=fixture();d.task.materials.push({...d.task.materials[0],material_id:'m2',page_index:7});
  d.facts.materials.push({...d.facts.materials[0],source:{material_id:'m2',page_index:7}});
  d.facts.labels[0].sources=[{material_id:'m2',page_index:7}];ok(d);
  d.facts.labels[0].sources[0].page_index=1;bad(d,'facts.labels[0].sources[0]');
});
for(const [kind,keys] of [
  ['labels',['scope_complete','voided','model','material_number','carrier','printed_or_pasted','attachment','connection_visible','connection_source']],
  ['certificates',['scope_complete','voided','material_number','covered_models_status','covered_models','start_date','end_date']]
])test('field_sources mirrors real subclass fields: '+kind,()=>{
  assert.deepEqual(sourceFields(kind),keys);
  const d=fixture(),r=d.facts[kind][0];r.field_sources=Object.fromEntries(keys.map(k=>[k,r.sources]));ok(d);
  for(const key of ['record_id','sources','field_sources','made_up','model.value']){
    r.field_sources={[key]:r.sources};bad(d,'facts.'+kind+'[0].field_sources.'+key);
  }
  r.field_sources={[keys[0]]:[]};bad(d,'facts.'+kind+'[0].field_sources.'+keys[0]);
  assert.match(validatePayload(d).errors['facts.'+kind+'[0].field_sources.'+keys[0]],/项数须为1～64/);
});
test('TextFact invalid state and null/missing/text distinctions have exact paths',()=>{
  const d=fixture(),r=d.facts.labels[0];r.model={status:'invalid',value:null};bad(d,'facts.labels[0].model.status');
  for(const v of [null,'',false,1,{}]){r.model={status:'value',value:v};bad(d,'facts.labels[0].model.value');}
  for(const state of ['absent','unreadable','unknown']){r.model={status:state,value:''};bad(d,'facts.labels[0].model.value');r.model.value=null;ok(d);}
  r.model={status:'value',value:'  O0-I1  '};ok(d);assert.equal(r.model.value,'  O0-I1  ');
});
test('bbox explicit null and omission accepted; empty and typed coordinates rejected',()=>{
  const d=fixture(),s=d.facts.labels[0].sources[0];ok(d);s.bbox=null;ok(d);
  for(const v of [[],['','','',''],[false,0,1,1],[0,0,Infinity,1],[0,0,1,null]]){s.bbox=v;bad(d,'facts.labels[0].sources[0].bbox');}
});
test('covered_models errors identify array and individual controls',()=>{
  const d=fixture(),r=d.facts.certificates[0];r.covered_models_status='value';
  for(const v of [[],null]){r.covered_models=v;bad(d,'facts.certificates[0].covered_models');}
  r.covered_models=['valid',''];bad(d,'facts.certificates[0].covered_models[1]');
  for(const status of ['absent','unreadable','unknown']){r.covered_models_status=status;r.covered_models=[];bad(d,'facts.certificates[0].covered_models');r.covered_models=null;ok(d);}
});
