import test from 'node:test';
import assert from 'node:assert/strict';
import { readFileSync } from 'node:fs';
import { fileURLToPath } from 'node:url';
import { registerHooks } from 'node:module';
import { transformSync } from 'rolldown/utils';
import React from 'react';
import { renderToStaticMarkup } from 'react-dom/server';
import { emptyDraft, createSubmission, validatePayload } from '../src/manualAuditForm.js';

globalThis.fetch = () => { throw new Error('Real HTTP forbidden'); };
registerHooks({ load(url, context, next) {
  if (url.startsWith('file:') && url.endsWith('.jsx')) {
    const path=fileURLToPath(url),result=transformSync(path,readFileSync(path,'utf8'),{lang:'jsx',jsx:{runtime:'classic'}});
    assert.deepEqual(result.errors,[]);return {format:'module',source:result.code,shortCircuit:true};
  }
  return next(url,context);
} });
const {default:App}=await import('../src/App.jsx');
const {ManualAuditFormView}=await import('../src/components/ManualAuditForm.jsx');
const {fieldId,SourceEditor}=await import('../src/components/ManualFactFields.jsx');

// Stateless component tree + real handlers. This is not a browser/DOM/layout test.
function expand(node) {
  if(Array.isArray(node))return node.map(expand);
  if(!React.isValidElement(node))return node;
  if(typeof node.type==='function')return expand(node.type(node.props));
  return {type:node.type,props:node.props,children:expand(node.props.children)};
}
function all(node, predicate) {
  if(Array.isArray(node))return node.flatMap(x=>all(x,predicate));
  if(!node || typeof node!=='object')return [];
  return [...(predicate(node)?[node]:[]),...all(node.children,predicate)];
}
function text(node) {
  if(Array.isArray(node))return node.map(text).join('');
  if(node && typeof node==='object')return text(node.children);
  return node==null?'':String(node);
}
function harness(api={prepareAudit:()=>{throw Error('unexpected POST');}}) {
  let draft=emptyDraft(),state={status:'editing',errors:{},message:''};const routes=[];
  const controller=createSubmission({api,navigate:r=>routes.push(r),onChange:s=>{state=s;}});
  const props=()=>({draft,change:d=>{draft=d;},state,submit:()=>controller.start(draft),retry:()=>controller.retry(),beginNew:()=>controller.beginNew(),focusError:()=>{}});
  const tree=()=>expand(ManualAuditFormView(props()));
  return {tree,props,routes,controller,get draft(){return draft;},get state(){return state;},
    click(label){const b=all(tree(),n=>n.type==='button' && text(n).trim()===label)[0];assert.ok(b,label);assert.ok(!b.props.disabled,label);return b.props.onClick?.();},
    input(path,value){const n=all(tree(),n=>n.props?.name===path)[0];assert.ok(n,path);n.props.onChange({target:{value}});},
    submit(){return all(tree(),n=>n.type==='form')[0].props.onSubmit({preventDefault(){}});},
    html(){return renderToStaticMarkup(React.createElement(ManualAuditFormView,props()));},
  };
}
function fillTask(h){h.input('task.audit_unit_id','unit');h.input('task.sample_id','sample');h.input('task.rule_version','3.0');h.input('task.review_date','2028-02-29');}

test('new route mounts form; detail remains an unloaded detail page',()=>{
  for(const [hash,form] of [['#/audits/new',true],['#/audits/a1',false]]){
    globalThis.window={location:{hash}};const html=renderToStaticMarkup(React.createElement(App));
    assert.equal(html.includes('class="manual-form"'),form);assert.ok(html.includes(form?'尚未创建服务端任务':'任务详情尚未加载'));delete globalThis.window;
  }
});
test('five groups have native keyboard controls and no guessed observation defaults',()=>{
  const h=harness();const html=h.html();
  for(const title of ['1. 任务信息','2. 材料登记','3. 标签事实','4. 证明事实','5. 检查与提交'])assert.ok(html.includes(title));
  assert.equal(all(h.tree(),n=>n.type==='summary').length,4);assert.ok(html.includes('aria-live="polite"'));
  assert.equal(h.draft.task.rule_version,'');assert.equal(h.draft.task.review_date,'');assert.deepEqual(h.draft.task.metadata,{});
});
test('actual add/remove handlers for all dynamic record types',()=>{
  const h=harness();h.click('新增材料');h.click('新增标签记录');h.click('新增证明记录');
  assert.equal(h.draft.task.materials.length,1);assert.equal(h.draft.facts.materials.length,1);assert.equal(h.draft.facts.labels.length,1);assert.equal(h.draft.facts.certificates.length,1);
  h.input('task.materials[0].material_id','m');assert.equal(h.draft.facts.materials[0].source.material_id,'m');
  h.click('删除标签记录 1');h.click('删除证明记录 1');h.click('删除材料 1（不自动删除其他记录的引用）');
  assert.deepEqual(h.draft.facts,{materials:[],labels:[],certificates:[]});
});
test('metadata omit/null/value, false and TextFact controls keep distinct values',()=>{
  const h=harness();h.input('task.metadata.market.mode','null');assert.equal(h.draft.task.metadata.market,null);
  h.input('task.metadata.market.mode','value');h.input('task.metadata.market',' Q ');assert.equal(h.draft.task.metadata.market,' Q ');
  h.input('task.metadata.market.mode','omit');assert.equal(Object.hasOwn(h.draft.task.metadata,'market'),false);
  h.click('新增标签记录');h.input('facts.labels[0].scope_complete','false');assert.equal(h.draft.facts.labels[0].scope_complete,false);
  h.input('facts.labels[0].printed_or_pasted','null');assert.equal(h.draft.facts.labels[0].printed_or_pasted,null);
  h.input('facts.labels[0].model.status','value');h.input('facts.labels[0].model.value','O0-I1');assert.equal(h.draft.facts.labels[0].model.value,'O0-I1');
  h.input('facts.labels[0].model.status','unreadable');assert.equal(h.draft.facts.labels[0].model.value,null);
});
test('advanced sources and coverage list handlers are available',()=>{
  const h=harness();h.click('新增标签记录');h.click('添加来源 · facts.labels[0].sources');assert.equal(h.draft.facts.labels[0].sources.length,1);
  h.input('facts.labels[0].field_sources.add','model');h.click('添加来源 · facts.labels[0].field_sources.model');assert.equal(h.draft.facts.labels[0].field_sources.model.length,1);
  h.click('删除字段来源 model');assert.deepEqual(h.draft.facts.labels[0].field_sources,{});
  h.click('新增证明记录');h.input('facts.certificates[0].covered_models_status','value');h.input('facts.certificates[0].covered_models[0]','A');h.click('添加覆盖型号');h.input('facts.certificates[0].covered_models[1]','B');assert.deepEqual(h.draft.facts.certificates[0].covered_models,['A','B']);h.click('删除覆盖型号 1');assert.deepEqual(h.draft.facts.certificates[0].covered_models,['B']);
});
test('field errors are adjacent and associated with controls',()=>{
  const h=harness();h.submit();assert.equal(h.state.status,'invalid');const html=h.html();
  assert.ok(html.includes('aria-invalid="true"'));assert.ok(html.includes(fieldId('task.audit_unit_id')+'-help'));assert.ok(html.includes('请修正字段'));assert.ok(html.includes('非空白字符串'));
});
test('pending form locks; successful response navigates once; no Run API',async()=>{
  let resolve,prepares=0;const api={prepareAudit(payload){prepares++;assert.deepEqual(validatePayload(payload).errors,{});return {submit:()=>new Promise(r=>{resolve=r;})};},prepareRun:()=>assert.fail('Run forbidden'),createRun:()=>assert.fail('Run forbidden')};
  const h=harness(api);fillTask(h);const pending=h.controller.start(h.draft);h.submit();assert.equal(prepares,1);
  assert.ok(h.html().includes('正在提交'));assert.ok(all(h.tree(),n=>n.type==='fieldset' && n.props.disabled).length);
  resolve({audit_id:'from-server'});await pending;h.submit();assert.deepEqual(h.routes,['#/audits/from-server']);
});
test('failure never navigates; unknown outcome only offers original retry',async()=>{
  let prepares=0;const h=harness({prepareAudit(){prepares++;return {async submit(){throw {kind:'network',outcomeUnknown:true};}};}});fillTask(h);
  await h.controller.start(h.draft);assert.deepEqual(h.routes,[]);assert.ok(h.html().includes('任务可能已创建'));assert.ok(!h.html().includes('明确开始新提交并修改内容'));
  await h.click('使用原句柄重试（同键同内容）');assert.equal(prepares,1);
});
test('responsive and focus styles exist; no browser layout claim',()=>{
  const css=readFileSync(new URL('../src/manualAuditForm.css',import.meta.url),'utf8');
  assert.match(css,/@media\(max-width:760px\)/);assert.match(css,/minmax\(0,1fr\)/);assert.match(css,/focus-visible/);assert.match(css,/overflow-wrap:anywhere/);
  const h=harness();assert.equal(all(h.tree(),n=>n.type==='input' && !n.props.id).length,0);
});


function fillMaterial(h,index,id,page=1){
  h.input('task.materials['+index+'].material_id',id);
  h.input('task.materials['+index+'].role','人工登记');
  h.input('task.materials['+index+'].relative_path',id+'.png');
  h.input('task.materials['+index+'].media_type','image/png');
  h.input('task.materials['+index+'].page_index',String(page));
  for(const [key,value] of Object.entries({access:'ok',content_kind:'package',source_type:'photo',inspection:'complete'}))
    h.input('facts.materials['+index+'].'+key,value);
}
test('SourceEditor maps selected index to exact material/page and keeps same-page bbox',()=>{
  const materials=[{material_id:'a',page_index:7},{material_id:'b',page_index:3}];
  let value={material_id:'b',page_index:3,bbox:[.1,.2,.4,.5]},changes=0;
  const tree=()=>expand(React.createElement(SourceEditor,{value,materials,path:'source',errors:{},onChange:v=>{value=v;changes++;}}));
  const select=()=>all(tree(),n=>n.type==='select')[0];
  assert.equal(select().props.value,'1');
  select().props.onChange({target:{value:'1'}});assert.equal(changes,0);assert.deepEqual(value.bbox,[.1,.2,.4,.5]);
  for(const invalid of ['-1','2','1.5','01',' ','NaN','7','9007199254740992'])
    select().props.onChange({target:{value:invalid}});
  assert.equal(changes,0);
  select().props.onChange({target:{value:'0'}});assert.deepEqual(value,{material_id:'a',page_index:7,bbox:null});
  select().props.onChange({target:{value:''}});assert.deepEqual(value,{material_id:'',page_index:'',bbox:null});
});
for(const edit of ['rename','repage','delete'])test('actual material '+edit+' handlers preserve references and reveal exact errors',()=>{
  const h=harness();fillTask(h);h.click('新增材料');fillMaterial(h,0,'original',7);
  h.click('新增标签记录');h.click('添加来源 · facts.labels[0].sources');
  h.input('facts.labels[0].sources[0].material_id','0');
  h.input('facts.labels[0].field_sources.add','model');h.click('添加来源 · facts.labels[0].field_sources.model');
  h.input('facts.labels[0].field_sources.model[0].material_id','0');
  const before=JSON.stringify(h.draft.facts.labels[0]);
  if(edit==='rename')h.input('task.materials[0].material_id','changed');
  if(edit==='repage')h.input('task.materials[0].page_index','8');
  if(edit==='delete')h.click('删除材料 1（不自动删除其他记录的引用）');
  assert.equal(JSON.stringify(h.draft.facts.labels[0]),before);
  h.submit();
  for(const p of ['facts.labels[0].sources[0]','facts.labels[0].field_sources.model[0]']){
    assert.ok(h.state.errors[p]);const issue=all(h.tree(),n=>n.props?.id===fieldId(p))[0];
    assert.equal(issue.props.role,'alert');assert.equal(issue.props.tabIndex,-1);
  }
});
test('empty source group error is shown and focusable; field control IDs match names',()=>{
  const h=harness();fillTask(h);h.click('新增标签记录');h.input('facts.labels[0].field_sources.add','model');h.submit();
  const path='facts.labels[0].field_sources.model';
  assert.match(h.state.errors[path],/项数须为1～64/);
  const issue=all(h.tree(),n=>n.props?.id===fieldId(path))[0];assert.equal(issue.props.role,'alert');
  for(const n of all(h.tree(),n=>['input','select'].includes(n.type)&&n.props.name)){
    assert.equal(n.props.id,fieldId(n.props.name));
    assert.equal(n.props['aria-describedby'],n.props.id+'-help');
  }
});
test('coverage item error is linked to the actual item control',()=>{
  const h=harness();fillTask(h);h.click('新增证明记录');
  h.input('facts.certificates[0].covered_models_status','value');h.submit();
  const p='facts.certificates[0].covered_models[0]';
  assert.ok(h.state.errors[p]);
  const control=all(h.tree(),n=>n.props?.name===p)[0];
  assert.equal(control.props['aria-invalid'],true);
  assert.equal(control.props.id,fieldId(p));assert.ok(h.html().includes(fieldId(p)+'-help'));
});
test('numeric pages stay fractional for rejection; text observations keep original characters',()=>{
  const h=harness();fillTask(h);h.click('新增材料');fillMaterial(h,0,'m');
  h.input('task.materials[0].page_index','1.5');
  assert.equal(h.draft.task.materials[0].page_index,1.5);
  assert.ok(validatePayload(h.draft).errors['task.materials[0].page_index']);
  assert.ok(validatePayload(h.draft).errors['facts.materials[0].source.page_index']);
  h.click('新增证明记录');h.input('facts.certificates[0].start_date.status','value');
  h.input('facts.certificates[0].start_date.value',' ２０２８-０２-３０ ');
  assert.equal(h.draft.facts.certificates[0].start_date.value,' ２０２８-０２-３０ ');
  assert.equal(validatePayload(h.draft).errors['facts.certificates[0].start_date.value'],undefined);
  assert.ok(h.html().includes('此提示不阻止提交'));
});
test('bbox editing retains invalid blanks and numeric types until validation',()=>{
  let value={material_id:'m',page_index:1,bbox:null};
  const tree=()=>expand(React.createElement(SourceEditor,{value,materials:[{material_id:'m',page_index:1}],path:'source',errors:{},onChange:v=>{value=v;}}));
  all(tree(),n=>n.type==='input'&&n.props.type==='checkbox')[0].props.onChange({target:{checked:true}});
  assert.deepEqual(value.bbox,['','','','']);
  all(tree(),n=>n.props?.name==='source.bbox.0')[0].props.onChange({target:{value:'0.125'}});
  assert.deepEqual(value.bbox,[0.125,'','','']);
  all(tree(),n=>n.props?.name==='source.bbox.0')[0].props.onChange({target:{value:''}});
  assert.deepEqual(value.bbox,['','','','']);
});
