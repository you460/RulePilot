import React, { useEffect, useRef, useState } from 'react';
import { API_BASE_URL } from '../api.js';

const names = {pending:'待办', unavailable:'无执行器', working:'处理中', failed:'失败', complete:'完成', unconfirmed:'待核实'};

async function request(path, method = 'GET') {
  const response = await fetch(API_BASE_URL + '/rule-batches' + path, {method, cache:'no-store'});
  const data = await response.json();
  if (!response.ok) throw Error(typeof data.detail === 'string' ? data.detail : '批次服务未能完成请求');
  return data;
}

export default function RuleBatches({batchId}) {
  const [items, setItems] = useState([]);
  const [batch, setBatch] = useState(null);
  const [filter, setFilter] = useState('');
  const [error, setError] = useState('');
  const [busy, setBusy] = useState(false);
  const running = useRef(false);
  const mounted = useRef(false);
  useEffect(() => {
    mounted.current = true;
    let current = true;
    (async () => {
      try {
        const list = await request('');
        if (current) setItems(list.items);
        if (batchId) {
          const result = await request('/' + batchId);
          if (current) setBatch(result);
        }
      } catch (e) { if (current) setError(e.message); }
    })();
    return () => { current = false; mounted.current = false; };
  }, [batchId]);

  async function act(operation) {
    if (running.current) return;
    running.current = true; setBusy(true); setError('');
    try { await operation(); }
    catch (e) { if (mounted.current) setError(e.message + '。可刷新本批核对任务状态。'); }
    finally { running.current = false; if (mounted.current) setBusy(false); }
  }
  async function runMember(member) {
    const job = member.history.at(-1);
    const id = job ? job.retry_id : member.first_job;
    const result = await request('/' + batch.id + '/members/' + member.rule + '/attempts/' + id, 'POST');
    if (mounted.current) setBatch(result);
    return result;
  }
  async function resume() {
    let current = await request('/' + batch.id);
    while (mounted.current) {
      const next = current.members.find(m => m.status === 'pending');
      if (!next) break;
      current = await runMember(next);
    }
  }
  return <section className="panel"><h2>进阶规则构建批次</h2>
    <button disabled={busy} onClick={() => act(async () => {
      const pendingKey = 'rulepilot.pendingBuildBatch';
      const id = localStorage.getItem(pendingKey) || crypto.randomUUID();
      localStorage.setItem(pendingKey, id);
      const result = await request('/' + id, 'POST');
      if (result.id !== id) throw Error('新建批次响应与请求键不符');
      if (localStorage.getItem(pendingKey) === id) localStorage.removeItem(pendingKey);
      if (mounted.current) window.location.hash = '#/rules/batches/' + result.id;
    })}>从官方 60 条规则新建批次</button>
    {items.length > 0 && <label>已有批次 <select value={batchId || ''} disabled={busy}
      onChange={e => {window.location.hash = '#/rules/batches/' + e.target.value;}}>
      <option value="" disabled>选择批次</option>{items.map(item =>
        <option key={item.id} value={item.id}>{item.created} · {item.id.slice(0,8)}</option>)}</select></label>}
    {error && <p role="alert">{error}</p>}
    {batch && <><h3>批次 {batch.id}</h3>
      <p>{Object.entries(batch.counts).map(([key,n]) => names[key] + ' ' + n).join(' · ')} · 共 {batch.members.length} 条</p>
      <button disabled={busy} onClick={() => act(async () => setBatch(await request('/' + batch.id)))}>刷新本批</button>
      <button disabled={busy || !batch.counts.pending} onClick={() => act(resume)}>续跑待办成员</button>
      {busy && <p role="status">正在核对或执行构建…</p>}
      <label>按状态筛选 <select value={filter} onChange={e=>setFilter(e.target.value)}><option value="">全部</option>
        {Object.entries(names).map(([key,name])=><option key={key} value={key}>{name}</option>)}</select></label>
      <ul>{batch.members.filter(m => !filter || m.status === filter).map(m =>
        <li key={m.rule}><details><summary>{m.rule} · {m.title} · {m.version} · {names[m.status]}</summary>
          {m.status === 'pending' && <button disabled={busy} onClick={() => act(() => runMember(m))}>构建 {m.rule}</button>}
          {m.status === 'failed' && <button disabled={busy} onClick={() => act(() => runMember(m))}>重试 {m.rule}</button>}
          {m.status === 'unavailable' && <p>创建批次时尚未登记此规则的执行器。</p>}
          {m.denied.map(r => <p key={r.request_id}>请求 {r.request_id} · {r.reason}</p>)}
          {m.history.map(job => <p key={job.job_id} style={{overflowWrap:'anywhere'}}>
            {job.job_id} · {names[job.status]} · 退出码 {job.exit_code ?? '未知'}
            {job.root_sha256 && <> · SHA-256 <code>{job.root_sha256}</code></>}
            {job.error && <> · {job.error}</>}</p>)}
        </details></li>)}</ul></>}
  </section>;
}

