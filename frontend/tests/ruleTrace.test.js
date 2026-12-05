import test from 'node:test';
import assert from 'node:assert/strict';
import {verifyTrace,referencedClauses} from '../src/ruleTrace.js';

const prediction = {rule_id:'B001',rule_version:'3.0',artifact_version:'example'};
function file(path,obj) {
  const bytes = new TextEncoder().encode(JSON.stringify(obj));
  return {webkitRelativePath:'build/'+path,size:bytes.length,arrayBuffer:async()=>bytes};
}
const entry = {...prediction,path:'engine/B001/3.0',sha256:'bad'};
const manifest = entries => file('artifact_manifest.json',{entries});

test('进阶规则按指定版本读取清单', async()=>{
  for (const rule_id of ['R001','R057','R060'])
    await assert.rejects(verifyTrace([manifest([])],null,{...prediction,rule_id}),/缺少指定版本或有重复/);
  for (const [rule_id,rule_version] of [['R000','3.0'],['R061','3.0'],['R057','3.1']])
    await assert.rejects(verifyTrace([manifest([])],null,{...prediction,rule_id,rule_version}),/无法核对此规则或版本/);
});

test('版本缺失、重复和其他构建的同版本均拒绝', async()=>{
  for (const entries of [[],[entry,entry],[{...entry,rule_version:'3.1'}]])
    await assert.rejects(verifyTrace([manifest(entries)],null,prediction),/缺少指定版本或有重复/);
  await assert.rejects(verifyTrace([manifest([{...entry,artifact_version:'other'}])],null,prediction),/与清单不符/);
});
test('冲突路径及缺失原文不展示其他版本', async()=>{
  await assert.rejects(verifyTrace([manifest([]),manifest([])],null,prediction),/路径冲突/);
  await assert.rejects(verifyTrace([manifest([entry]),file('engine/B001/3.1/rules/record.json',{})],null,prediction),/缺少产物文件：engine\/B001\/3.0\/rules\/record.json/);
});
test('保留理由的原始条款范围',()=>{
  const text='前言\n1. 第一项\n2. 第二项\n3. 第三项';
  assert.deepEqual(referencedClauses('B001.1-3: 满足',text),text.split('\n').slice(1));
  assert.deepEqual(referencedClauses('B001.2: 拒绝',text),['2. 第二项']);
  assert.deepEqual(referencedClauses('执行失败',text),[]);
});
