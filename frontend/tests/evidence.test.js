import test from 'node:test';
import assert from 'node:assert/strict';
import {locate,parseRows} from '../src/evidence.js';
const m={material_id:'sheet',page_index:9,relative_path:'b/page.png',media_type:'image/png'};
const task={audit_unit_id:'test',rule_id:'B001',rule_version:'3.1',materials:[m]};
const ref={material_id:'sheet',page_index:9,bbox:[.1,.2,.5,.6]};
const files=['a','b'].map(d=>({webkitRelativePath:'root/'+d+'/page.png'}));
test('uses registered relative path and source page',()=>{
 assert.equal(locate(task,[task],ref,files).file,files[1]);
 assert.equal(locate(task,[task],{...ref,bbox:null},files).box,null);
 for(const [t,e,f] of [[task,{...ref,page_index:2},files],[task,ref,[files[0]]],
   [{...task,materials:[m,m]},ref,files],[task,{...ref,bbox:[0,0,2,1]},files],
   [{...task,rule_version:'3.0'},ref,files],[task,{...ref,material_id:'absent'},files]])
   assert.throws(()=>locate(task,[t],e,f));
});
test('rejects duplicate units and malformed JSONL',()=>{
 assert.throws(()=>parseRows([task,task].map(x=>JSON.stringify(x)).join('\n'),'tasks'),/重复/);
 assert.throws(()=>parseRows('{','tasks'),/第 1 行/);
});
