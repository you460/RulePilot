import React, {useEffect,useState} from 'react';
import {API_BASE_URL} from '../api.js';
import {labels,scopes} from '../reviewData.js';
import {compareRuns} from '../compareRuns.js';

const groups={fixed:'修复',new_error:'新增错误',unchanged:'联合对错未变',excluded:'范围外'};
const reasons={outside_scope:'范围外 ID',artifact_version_not_executed:'产物版本不匹配',
  duplicate_output:'同一 ID 有重复输出',missing:'缺少输出',error:'执行失败'};

function explain(issue){
  const parts=issue.split('/');
  const side=parts.length===2?(parts[0]==='baseline'?'基线：':'对比版：'):'';
  return side+(reasons[parts.at(-1)] || parts.at(-1));
}
function side(label,records){
  return <div><strong>{label}</strong>{records.length ? records.map((r,i)=><p key={i}>
    {r.rule_id} · {r.rule_version}　{labels[r.label]||r.label} / {scopes[r.applicability]||r.applicability}</p>) : <p>无输出</p>}</div>;
}

export default function ResultCompare(){
  const [example,select]=useState('repair'),[data,setData]=useState(null),[error,setError]=useState('');
  const [files,setFiles]=useState({baseline:null,candidate:null});
  useEffect(()=>{
    let active=true;
    setData(null);setError('');
    if(example==='files' && (!files.baseline || !files.candidate))return;
    const read=example==='files' ? Promise.all([files.baseline,files.candidate].map(async file=>{
      if(file.size>64*1024*1024)throw Error('评估文件超过 64 MB。');
      try{return JSON.parse(await file.text());}catch{throw Error('无法解析评估文件 JSON。');}
    })).then(([a,b])=>compareRuns(a,b)) : fetch(API_BASE_URL+'/result-comparisons/'+example).then(async response=>{
      if(!response.ok)throw Error('无法读取对比结果');
      return response.json();
    });
    read.then(value=>{if(active)setData(value);}).catch(e=>{if(active)setError(e.message);});
    return ()=>{active=false;};
  },[example,files]);
  return <section className="panel">
    <label>对比来源 <select value={example} onChange={e=>{setData(null);setError('');select(e.target.value);}}>
      <option value="repair">反馈集 · 受控基线与通过门槛的候选</option><option value="protection">保护集 · 受控基线与被拦截的候选</option><option value="files">选择两次实际运行</option>
      <option value="paired">合成样例 · 完整配对</option><option value="incomplete">合成样例 · 含缺失与无效记录</option>
    </select></label>
    {example==='files' && <><p>选择评估端为同一组任务导出的两份运行报告。</p>
      {Object.entries({baseline:'基线评估文件',candidate:'对比版评估文件'}).map(([key,label])=>
        <label key={key}>{label} <input type="file" accept=".json" onChange={e=>{
          const file=e.target.files[0] || null;setFiles(previous=>({...previous,[key]:file}));
        }}/></label>)}</>}
    {error && <p role="alert">{error}</p>}
    {!error && !data && (example!=='files' || (files.baseline && files.candidate)) && <p role="status">正在读取结果…</p>}
    {data && <>
      <p>范围内 {data.scope_count} 个审核 ID，双方均有有效判定 {data.rows.filter(r=>r.decision_changed!==null).length} 个。</p>
      <details><summary>查看参与对比的执行版本</summary>{Object.entries(data.baseline_versions).map(([rule,version])=><p key={rule}>
        {rule} · 基线 {version} · 对比版 {data.candidate_versions[rule]}</p>)}</details>

      <p>判定改变（标签或适用性变化）：{data.rows.filter(r=>r.decision_changed===true).length} 个双方均有有效判定的 ID。</p>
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
