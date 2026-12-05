import test from 'node:test';
import assert from 'node:assert/strict';
import {saveRules,loadRules} from '../src/ruleStorage.js';
import {parseAdvancedRules} from '../src/ruleImport.js';

test('restores validated active IDs, text, versions and original line numbers',()=>{
  let raw=null;
  const store={getItem:()=>raw,setItem:(_,value)=>{raw=value;}};
  assert.equal(loadRules(store),null);
  const rows=Array.from({length:60},(_,i)=>JSON.stringify({rule_id:'R'+String(60-i).padStart(3,'0'),
    title:'Title',rule_text:'a\nb',version:'3.0',unused:'private-extra'}));
  const rules=parseAdvancedRules(rows.join('\n\n'));
  saveRules(store,'dir/rules.jsonl',rules);
  assert.ok(!raw.includes('dir/')&&!raw.includes('private-extra'));
  assert.deepEqual(loadRules(store),{name:'rules.jsonl',rules});
  raw=raw.replace('R001','R002');
  assert.throws(()=>loadRules(store));
});
