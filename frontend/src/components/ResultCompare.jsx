import React, {useEffect,useState} from 'react';
import {API_BASE_URL} from '../api.js';

const groups={fixed:'修复',new_error:'新增错误',unchanged:'联合对错未变',excluded:'不可比较'};
const reasons={outside_scope:'范围外 ID',artifact_version_not_executed:'产物版本不匹配',
  duplicate_output:'同一 ID 有重复输出',missing:'缺少输出',error:'执行失败'};

function explain(issue){
  const parts=issue.split('/');
  const side=parts.length===2?(parts[0]==='baseline'?'基线：':'对比版：'):'';
  return side+(reasons[parts.at(-1)] || parts.at(-1));
}
function side(label,records){
  return <div><strong>{label}</strong>{records.length ? records.map((r,i)=><p key={i}>
    {r.rule_id} {r.rule_version} · {r.artifact_version} · {r.label} / {r.applicability}</p>) : <p>无输出</p>}</div>;
}

export default function ResultCompare(){
  const [example,select]=useState('paired'),[data,setData]=useState(null),[error,setError]=useState('');
  useEffect(()=>{
    let active=true;
    fetch(API_BASE_URL+'/result-comparisons/'+example).then(async response=>{
      if(!response.ok)throw Error('无法读取对比结果');
      return response.json();
    }).then(value=>{if(active)setData(value);}).catch(e=>{if(active)setError(e.message);});
    return ()=>{active=false;};
  },[example]);
  return <section className="panel">
    <label>合成评估结果 <select value={example} onChange={e=>{setData(null);setError('');select(e.target.value);}}>
      <option value="paired">完整配对</option><option value="incomplete">含不可比较记录</option>
    </select></label>
    {error && <p role="alert">{error}</p>}
    {!error && !data && <p role="status">正在读取结果…</p>}
    {data && <>
      <p>范围内 {data.scope_count} 个审核 ID，可比较 {data.rows.filter(r=>r.group!=='excluded').length} 个。</p>
      {Object.entries(data.baseline_versions).map(([rule,version])=><p key={rule}>
        {rule} · 基线 {version} · 对比版 {data.candidate_versions[rule]}</p>)}
      <p>联合正确要求输出合法，标签与适用性均正确。本地仅比较双方都有唯一、合法且版本匹配的已完成判定。缺失、错版等单列，范围外 ID 不计入范围分母。</p>
      <p>判定改变（标签或适用性变化）：{data.rows.filter(r=>r.decision_changed===true).length} 个可比较 ID。</p>
      {Object.entries(groups).map(([key,label])=>{
        const members=data.rows.filter(row=>row.group===key);
        return <section key={key} aria-label={label}><h2>{label} · {members.length}</h2>
          {members.map(row=><details key={row.id}><summary>{row.id}</summary>
            {side('基线',row.baseline)}{side('对比版',row.candidate)}
            <p>{row.issues.length ? row.issues.map(explain).join('；') : row.decision_changed?'判定已改变':'判定未改变'}</p>
          </details>)}</section>;
      })}
    </>}
  </section>;
}
