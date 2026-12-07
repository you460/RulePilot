import React, { useCallback, useEffect, useRef, useState } from 'react';
import { api, newRequestKey } from '../api.js';
import { routeFor } from '../navigation.js';
import LoadPanel from './LoadPanel.jsx';
import ManualAuditForm from './ManualAuditForm.jsx';

function Detail({ auditId }) {
  const load = useCallback(signal => api.getAudit(auditId, { signal }), [auditId]);
  const busy = useRef(false);
  const mounted = useRef(false);
  const [pending, setPending] = useState(false);
  const [error, setError] = useState('');
  useEffect(() => { mounted.current = true; return () => { mounted.current = false; }; }, []);
  async function execute() {
    if (busy.current) return;
    busy.current = true; setPending(true); setError('');
    const slot = 'rulepilot.manual.run.' + auditId;
    try {
      const key = sessionStorage.getItem(slot) || newRequestKey();
      sessionStorage.setItem(slot, key);
      const run = await api.createRun(auditId, { request_key: key });
      if (run.audit_id !== auditId) throw Error('返回的任务 ID 不一致');
      if (mounted.current && window.location.hash === routeFor('audit', auditId)) {
        window.location.hash = routeFor('run', run.run_id);
        sessionStorage.removeItem(slot);
      }
    } catch (e) {
      if (mounted.current) setError(e.code || e.message);
    } finally {
      busy.current = false;
      if (mounted.current) setPending(false);
    }
  }
  return <LoadPanel title={'任务详情 · ' + auditId} load={load}>{a => <>
    <p>{a.audit_unit_id} · {a.rule_id} {a.rule_version} · 审核日期 {a.review_date}</p>
    <details><summary>查看登记任务与材料</summary><pre>{JSON.stringify(a.task, null, 2)}</pre></details>
    <details><summary>查看人工录入事实</summary><pre>{JSON.stringify(a.facts, null, 2)}</pre></details>
    <button disabled={pending} onClick={execute}>{pending ? '正在执行…' : error ? '重试本次执行' : '执行人工审核'}</button>
    {error && <p role="alert">执行请求失败：{error}。重试将复用本次请求键。</p>}
  </>}</LoadPanel>;
}
export default function AuditWorkspace({ auditId }) {
  return auditId ? <Detail key={auditId} auditId={auditId}/> : <ManualAuditForm/>;
}
