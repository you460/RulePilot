import React, { useEffect, useState } from 'react';
import { api } from '../api.js';
import {
  request,
  decodePage,
  dateText,
  labels,
  download,
} from '../reviewData.js';
import AuditReport, { Badge } from './AuditReport.jsx';
import Icon from './Icon.jsx';

export default function History({ initialId, onRestore }) {
  const [records, setRecords] = useState([]),
    [ready, setReady] = useState(false),
    [id, select] = useState(initialId || '');
  const [q, search] = useState(''),
    [status, filter] = useState(''),
    [rule, byRule] = useState(''),
    [order, sort] = useState('desc');
  const [detail, setDetail] = useState(null),
    [error, setError] = useState(''),
    [busy, setBusy] = useState(false),
    [revision, reload] = useState(0);
  useEffect(() => {
    let active = true;
    setReady(false);
    setError('');
    request('/workbench/records')
      .then((rows) => {
        if (active) {
          setRecords(rows);
          setReady(true);
        }
      })
      .catch((e) => {
        if (active) setError(e.message);
      });
    return () => {
      active = false;
    };
  }, [revision]);
  const visible = records
    .filter(
      (r) =>
        (!rule || rule === r.rule) &&
        (!status ||
          status === (r.label || (r.kind === 'draft' ? 'draft' : 'error'))) &&
        [r.title, r.id, r.rule]
          .join(' ')
          .toLowerCase()
          .includes(q.trim().toLowerCase()),
    )
    .sort(
      (a, b) =>
        (Date.parse(b.created_at) - Date.parse(a.created_at)) *
        (order === 'desc' ? 1 : -1),
    );
  const row = visible.find((r) => r.id === id) || visible[0];
  useEffect(() => {
    let active = true;
    setDetail(null);
    if (!row) return;
    async function load() {
      if (row.kind === 'image') {
        const d = await request(
          '/workbench/records/' + encodeURIComponent(row.id),
        );
        return { ...d, pages: d.submission.pages.map(decodePage) };
      }
      if (row.kind === 'draft') return { audit: await api.getAudit(row.id) };
      const run = await api.getRun(row.id),
        audit = await api.getAudit(run.audit_id);
      return {
        result: { ...run, task: audit.task, facts: audit.facts },
        audit,
      };
    }
    setError('');
    load()
      .then((d) => {
        if (active) setDetail({ ...d, id: row.id });
      })
      .catch((e) => {
        if (active) setError(e.message);
      });
    return () => {
      active = false;
    };
  }, [row?.id, revision]);
  async function rerun() {
    if (!detail || busy) return;
    if (detail.submission) {
      onRestore(detail);
      return;
    }
    setBusy(true);
    setError('');
    try {
      const run = await api.prepareRun(detail.audit.audit_id).submit();
      select(run.run_id);
      reload((n) => n + 1);
    } catch (e) {
      setError(e.message);
    } finally {
      setBusy(false);
    }
  }
  const current = detail?.id === row?.id ? detail : null;
  return (
    <>
      <div className="toolbar">
        <label className="search">
          <Icon name="search" />
          <input
            aria-label="搜索审核记录"
            placeholder="搜索商品、规则或任务编号"
            value={q}
            onChange={(e) => search(e.target.value)}
          />
        </label>
        <select
          aria-label="审核状态"
          value={status}
          onChange={(e) => filter(e.target.value)}
        >
          <option value="">全部状态</option>
          {Object.entries(labels).map(([v, n]) => (
            <option key={v} value={v}>
              {n}
            </option>
          ))}
        </select>
        <select
          aria-label="规则筛选"
          value={rule}
          onChange={(e) => byRule(e.target.value)}
        >
          <option value="">全部规则</option>
          {[...new Set(records.map((r) => r.rule))].sort().map((n) => (
            <option key={n}>{n}</option>
          ))}
        </select>
        <select
          aria-label="时间排序"
          value={order}
          onChange={(e) => sort(e.target.value)}
        >
          <option value="desc">最新优先</option>
          <option value="asc">最早优先</option>
        </select>
        <button onClick={() => reload((n) => n + 1)}>刷新</button>
      </div>
      {error && <p role="alert">{error}</p>}
      <div className="library-layout">
        <aside className="sheet">
          <header className="sheet-head">
            <h2>审核任务</h2>
            <small className="push">{visible.length} 条</small>
          </header>
          <div className="item-list">
            {visible.map((r) => (
              <button
                key={r.id}
                aria-pressed={r.id === row?.id}
                onClick={() => select(r.id)}
              >
                <div className="line">
                  <strong>{r.title}</strong>
                  <Badge
                    label={r.label || (r.kind === 'draft' ? 'draft' : 'error')}
                  />
                </div>
                <small>
                  {r.rule}　{dateText(r.created_at)}
                </small>
              </button>
            ))}
            {!visible.length && (
              <p className="pad muted">
                {ready ? '没有符合条件的记录。' : '正在读取记录…'}
              </p>
            )}
          </div>
        </aside>
        <div>
          {current && (
            <div className="detail-tools">
              <small>
                {row.kind === 'image' ? '图片审核' : '人工事实审核'}
              </small>
              <button disabled={busy} onClick={rerun}>
                {row.kind === 'draft' ? '执行审核' : '重新审核'}
              </button>
              {current.result && (
                <button
                  onClick={() =>
                    download(current.result, 'review-' + row.id + '.json')
                  }
                >
                  导出结果
                </button>
              )}
            </div>
          )}
          {current?.result ? (
            <AuditReport
              key={row.id}
              result={current.result}
              pages={current.pages}
            />
          ) : (
            <div className="sheet pad">
              {row
                ? current?.audit
                  ? '已登记人工审核任务，执行后可查看报告。'
                  : '正在读取审核详情…'
                : '选择一条记录查看审核报告。'}
            </div>
          )}
        </div>
      </div>
    </>
  );
}
