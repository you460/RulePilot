import test from 'node:test';
import assert from 'node:assert/strict';
import {parseAdvancedRules,inspectAdvancedRules} from '../src/ruleImport.js';
const sample=Array.from({length:60},(_,i)=>({rule_id:'R'+String(i+1).padStart(3,'0'),version:'3.0',
  title:'测试',rule_text:'第一段\n第二段。',general_policy_version:'9.0'}));
const encode=rows=>rows.map(x=>JSON.stringify(x)).join('\r\n');
test('uses per-record version, preserves text and sorts IDs',()=>{
 const rules=parseAdvancedRules('\uFEFF'+encode([...sample].reverse()));
 assert.equal(rules[0].line,60);assert.equal(rules[0].version,'3.0');
 assert.equal(rules[0].text,sample[0].rule_text);
});
test('requires complete unique IDs, version evidence and full text',()=>{
 for(const [value,err] of [['{',/第 1 行/],[encode(sample.slice(1)),/R001/],[encode([...sample,sample[0]]),/重复 ID R001/],
   [encode([{...sample[0],version:undefined}]),/version/],[encode([{...sample[0],rule_text:' '}]),/rule_text/]])
   assert.throws(()=>parseAdvancedRules(value),err);
});

test('counts physical nonblank rows once and reports missing IDs separately',()=>{
 const raw=['',JSON.stringify({...sample[0],version:null}),JSON.stringify(sample[0]),'{',
   JSON.stringify(sample[1]),JSON.stringify({...sample[2],rule_id:'R061'})].join('\n');
 const r=inspectAdvancedRules(raw);
 assert.deepEqual(r.errors.map(x=>[x.line,x.code,x.id]),[
  [2,'invalid_version','R001'],[4,'invalid_json',null],[6,'invalid_rule_id','R061']]);
 assert.equal(r.rules.length,2);assert.equal(r.rows.length,5);
 assert.equal(r.rules[0].line,3);
 assert.equal(r.missing.length,58);assert.ok(!r.missing.includes('R001'));
 assert.equal(r.complete,false);
});
test('damaged rows do not displace any of the 60 valid members',()=>{
 const r=inspectAdvancedRules('{\n'+encode([{...sample[0],title:''},...sample,sample[0]]));
 assert.equal(r.rules.length,60);assert.deepEqual(r.missing,[]);
 assert.deepEqual(r.errors.map(row=>row.code),['invalid_json','missing_title','duplicate_id']);
});
test('empty or incomplete imports may have zero bad rows',()=>{
 for(const raw of ['',encode(sample.slice(2))]){
  const r=inspectAdvancedRules(raw);
  assert.equal(r.errors.length,0);assert.ok(r.missing.length);assert.equal(r.complete,false);
 }
});
