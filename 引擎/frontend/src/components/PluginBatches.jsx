import {currentSetting,saveSetting} from '../workspaceSettings.js';
import React, {useEffect,useRef,useState} from 'react';
import {API_BASE_URL} from '../api.js';

const endpoint=API_BASE_URL+'/plugin-batches';
const names={quality:'结论质量',evidence:'证据依据'};
const states={complete:'完成',disabled:'已禁用',error:'失败'};

function storedChoices() {
  try {
    const saved=JSON.parse(currentSetting('plugins') || '{}');
    return Object.fromEntries(Object.entries(saved).filter(([id,value])=>
      Object.hasOwn(names,id) && typeof value==='boolean'));
  } catch { return {}; }
}
async function read(url,options) {
  const response=await fetch(url,options);
  const data=await response.json();
  if (!response.ok) throw Error(typeof data.detail==='string'?data.detail:'插件服务请求失败');
  return data;
}

export default function PluginBatches({batchId}) {
  const [catalog,setCatalog]=useState(null),[enabled,setEnabled]=useState(storedChoices);
  const [batch,setBatch]=useState(null),[lookup,setLookup]=useState(batchId || '');
  const [error,setError]=useState(''),[busy,setBusy]=useState(false);
  const [revision,reload]=useState(0);
  const pending=useRef(false);
  async function choose(id,value) {
    setBusy(true);

    try {
      await saveSetting('plugins',JSON.stringify({...storedChoices(),[id]:value}));
      setEnabled({...enabled,[id]:value});
    } catch (error) { setError(error.message); } finally { setBusy(false); }
  }
  useEffect(()=>{
    let active=true;
    read(endpoint).then(data=>{if(active){
      setCatalog(data);
      setEnabled(prior=>Object.fromEntries(data.plugins.map(p=>[p.plugin_id,p.available && (prior[p.plugin_id]??true)])));
    }}).catch(e=>{if(active)setError(e.message);});
    return ()=>{active=false;};
  },[revision]);
  useEffect(()=>{
    let active=true;
    setBatch(null);setLookup(batchId || '');setError('');
    if(batchId)read(endpoint+'/'+batchId).then(b=>{if(active)setBatch(b);}).catch(e=>{if(active)setError(e.message);});
    return ()=>{active=false;};
  },[batchId,revision]);
  async function run(){
    if(pending.current)return;
    pending.current=true;setBusy(true);setError('');
    try{
      const data=await read(endpoint,{method:'POST',headers:{'Content-Type':'application/json'},body:JSON.stringify(enabled)});
      window.location.hash='#/plugins/'+data.batch_id;
    } catch(e){setError(e.message);}
    finally{pending.current=false;setBusy(false);}
  }
  async function downloadResults(){
    const id = batch.batch_id;
    try {
      const response = await fetch(endpoint+'/'+id+'/export');
      if (!response.ok) throw Error((await response.json()).detail || '导出失败');
      const url = URL.createObjectURL(await response.blob());
      const link = document.createElement('a');
      link.href = url;
      link.download = 'plugin-results-'+id+'.jsonl';
      document.body.append(link);
      link.click();
      link.remove();
      window.setTimeout(()=>URL.revokeObjectURL(url), 30000);
    } catch(e){setError('无法导出批次 '+id+'：'+e.message);}
  }
  function open(e){
    e.preventDefault();
    if(!/^[a-f\d]{8}(?:-[a-f\d]{4}){3}-[a-f\d]{12}$/i.test(lookup.trim())){
      setError('请输入完整的批次 ID。');return;
    }
    if(lookup.trim()===batchId)reload(x=>x+1);
    else window.location.hash='#/plugins/'+lookup.trim();
  }
  return <section className="panel">
    <h2>运行评估</h2>
    {catalog && <><p>登记数据集：{catalog.dataset}</p>
      <fieldset disabled={busy}><legend>本次启用的插件</legend>
        {catalog.plugins.map(p=><label key={p.plugin_id}><input type="checkbox" checked={!!enabled[p.plugin_id]}
          disabled={!p.available} onChange={e=>choose(p.plugin_id,e.target.checked)}/>
          {names[p.plugin_id]} · {p.plugin_id} {p.plugin_version}{p.available?'':' · 登记已禁用'}</label>)}</fieldset>
      <button disabled={busy} onClick={run}>{busy?'评估中…':'运行本批次'}</button></>}
    <form onSubmit={open}><label>查询批次 ID <input value={lookup} onChange={e=>setLookup(e.target.value)}/></label>
      <button disabled={busy || !lookup}>查看批次</button></form>
    {error && <p role="alert">{error} <button onClick={()=>reload(x=>x+1)}>重新加载</button></p>}
    {!catalog && !error && <p role="status">正在读取插件登记…</p>}
    {batchId && !batch && !error && <p role="status">正在查询批次…</p>}
    {batch && batch.batch_id===batchId && <section>
      <h2>批次结果</h2><p>{batch.batch_id} · {batch.status==='finished_with_errors'?'含插件失败':batch.status==='complete'?'已完成':'运行中'}</p>
      {['complete','finished_with_errors'].includes(batch.status) &&
        <button onClick={downloadResults}>导出插件结果（JSONL，每个插件一行）</button>}
      {batch.results.map(row=><article key={row.plugin_id} style={{overflowWrap:'anywhere'}}>
        <h3>{names[row.plugin_id]} · {row.plugin_id} · {states[row.status]}</h3>
        <p>{row.status==='disabled'?'本批次禁用':'本批次启用'} · worker PID {row.worker_pid??'无'}</p>
        {row.status==='error' && <p role="alert">{row.errors.map(e=>[e.code,e.detail].filter(Boolean).join(' · ')).join('；')}。请检查该插件的本机配置后重新运行；本批其他报告可继续查看。</p>}
        {row.status==='complete' && row.data && <p>{row.plugin_id==='quality'?'联合准确率 '+row.data.metrics.accuracy+' · Q '+row.data.metrics.quality:
          '支持 '+row.data.metrics.supported+' · 冲突 '+row.data.metrics.contradicted+' · 未知 '+row.data.metrics.unknown}</p>}
        {row.data && <details><summary>查看 {row.plugin_id} 报告</summary>
          <p>SHA-256 <code>{row.report_sha256}</code></p><pre style={{whiteSpace:'pre-wrap'}}>{JSON.stringify(row.data,null,2)}</pre></details>}
      </article>)}</section>}
  </section>;
}
