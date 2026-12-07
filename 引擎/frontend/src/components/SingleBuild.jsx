import {currentSetting,saveSetting} from '../workspaceSettings.js';
import React, { useEffect, useRef, useState } from 'react';
import { API_BASE_URL } from '../api.js';

export default function SingleBuild({selected}) {

  const [saved,setSaved] = useState(() => {
    try { return JSON.parse(currentSetting('last-build')); } catch { return null; }
  });
  const [id,setId] = useState(saved?.id || ''), [job,setJob] = useState(null);
  const [busy,setBusy] = useState(false), [error,setError] = useState('');
  const [record,setRecord] = useState(selected||null);
  const [inputError,setInputError] = useState('');
  const pending = useRef(false);
  async function remember(value) {
    await saveSetting('last-build',JSON.stringify(value));
    setSaved(value);
  }
  async function request(mode, target) {
    if (pending.current) return;
    const key = mode === 'new' ? crypto.randomUUID() : target || id.trim();
    if (!/^[\da-f]{8}(?:-[\da-f]{4}){3}-[\da-f]{12}$/i.test(key)) {
      setError('请输入有效的构建任务 ID。'); return;
    }
    const post = mode !== 'query';
    const attempt = mode === 'replay' ? saved : {
      id:key, rule_id:mode === 'retry' ? job.rule_id : record?.rule_id || 'B001',
      rule_version:mode === 'retry' ? job.rule_version : record?.version || '3.0',
      record:mode === 'new' ? record : null, parent:mode === 'retry' ? job.job_id : null, outstanding:post
    };
    pending.current = true;
    setBusy(true); setId(key); setError(''); setJob(null);
    try {
      if (post) await remember(attempt);
      else if (saved?.id !== key) await remember(attempt);
      const url = API_BASE_URL + '/builds';
      const lookup = () => fetch(url + '/' + key, {cache:'no-store'});
      let response;
      if (!post || mode === 'replay') response = await lookup();
      if (mode === 'replay' && response.ok) {
        const known = await response.clone().json();
        if (known.status === 'started') {
          setJob(known); return;
        }
      }
      if (post && (!response || response.ok || response.status === 404)) {
        response = await fetch(url, {method:'POST', headers:{'Content-Type':'application/json'},
          body:JSON.stringify({request_id:key,rule_id:attempt.rule_id || 'B001',rule_version:attempt.rule_version || '3.0',record:attempt.record,
            ...(attempt.parent ? {retry_of:attempt.parent} : {})})});
      }
      const result = await response.json();
      if (!response.ok) throw Error(typeof result.detail === 'string' ? result.detail : '服务拒绝了请求');
      if (result.job_id !== key) throw Error('任务 ID 与请求不符');
      if (post) await remember({...attempt,outstanding:false});
      setJob(result);
    } catch (e) { setError(e.message + '。请检查本机服务，再按任务 ID 查询。'); }
    finally { pending.current = false; setBusy(false); }
  }
  useEffect(() => { if (saved?.id) request('query',saved.id); }, []);
  return <section className="panel">
    <h2>单条规则构建</h2>
    <label>官方单条规则 JSON<textarea defaultValue={selected?JSON.stringify(selected):''} disabled={busy} placeholder="留空使用 B001 3.0；可粘贴官方 JSON 对象或 JSONL 中的一条记录。" onChange={event=>{
      const raw=event.target.value.trim();
      try {
        const value=raw ? JSON.parse(raw) : null;
        if (raw && (!value || typeof value.rule_id!=='string' || typeof value.version!=='string' || typeof value.rule_text!=='string')) throw Error();
        setRecord(value);setInputError('');
      } catch {setRecord(null);setInputError('请粘贴一条含 rule_id、version 和 rule_text 的完整 JSON 对象。');}
    }}/></label>
    {inputError && <p role="alert">{inputError}</p>}
    {!inputError && <p>待构建规则 {record?.rule_id || 'B001'} · {record?.version || '3.0'}</p>}
    <p>从服务端核准的官方记录构建。每次新建使用独立的任务目录。</p>
    <button disabled={busy || !!inputError} onClick={()=>request('new')}>发起单条构建</button>
    <label>构建任务 ID <input value={id} disabled={busy} onChange={e=>{setId(e.target.value);setJob(null);setError('');}}/></label>
    <button disabled={busy || !id} onClick={()=>request('query')}>查询构建记录</button>
    {saved?.outstanding && saved.id === id && job?.status !== 'started' &&
      <button disabled={busy} onClick={()=>request('replay',saved.id)}>核对并重放同一次请求</button>}
    {busy && <p role="status">正在等待本机构建服务…</p>}
    {error && <p role="alert">{error}</p>}
    {job && <article style={{overflowWrap:'anywhere'}}>
      <h3>{job.rule_id} {job.rule_version} · {{complete:'构建成功',failed:'构建失败',started:'已登记，暂无退出记录'}[job.status]}</h3>
      <p>任务 {job.job_id} · 进程 {job.pid ?? '尚无记录'} · 退出码 {job.exit_code ?? '尚无记录'}</p>
      {job.retry_of && <p>重试来源 <button disabled={busy} onClick={()=>request('query',job.retry_of)}>{job.retry_of}</button></p>}
      {job.retry_id && <button disabled={busy} onClick={()=>request('retry',job.retry_id)}>重试此失败任务</button>}
      {job.status === 'failed'  && <p role="alert">{job.error}。请检查该任务目录的输入、stderr.log 和服务端配置，修复后使用本任务的重试操作。</p>}
      {job.rule_text && <details><summary>查看本次构建的规则原文</summary><p style={{whiteSpace:"pre-wrap"}}>{job.rule_text}</p></details>}
      {job.entry && <dl><dt>规则原文与构建时保存的记录</dt><dd>{job.entry.path}/rules/record.json</dd><dt>清单条目</dt><dd>{job.entry.path}</dd><dt>产物版本</dt><dd>{job.entry.artifact_version}</dd>
        <dt>条目 SHA-256</dt><dd>{job.entry.sha256}</dd><dt>根 SHA-256</dt><dd>{job.root_sha256}</dd>
        <dt>清单文件 SHA-256</dt><dd>{job.manifest_sha256}</dd></dl>}
      <p>任务记录 <code>{job.argv?.at(-1)?.replace(/[\\/]build$/, '/job.json')}</code></p>
    </article>}
  </section>;
}
