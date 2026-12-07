import React, { useCallback } from 'react';
import { api } from '../api.js';
import { routeFor } from '../navigation.js';
import LoadPanel from './LoadPanel.jsx';

const labels = { pass: '通过', reject: '拒绝', ambiguous: '存疑' };
const applicability = { applicable: '适用', not_applicable: '不适用', unknown: '适用性未知' };
const kinds = { package: '包装', certificate: '证明文件', tag: '附签' };

function evidenceText(fact) {
  const match = typeof fact === 'string' && fact.match(/^Supplied (material observation|record): (.*)$/s);
  if (!match) return fact;
  try {
    const record = JSON.parse(match[2]);
    if (match[1] === 'material observation') return kinds[record.content_kind] || record.content_kind || '材料观察记录';
    const fields = [['型号', record.model?.value], ['材料编号', record.material_number?.value],
      ['覆盖型号', record.covered_models?.join('、')], ['有效起始日', record.start_date?.value],
      ['有效截止日', record.end_date?.value]];
    return fields.filter(([,value]) => value != null && value !== '').map(([name,value]) => name + ' ' + value).join(' · ') || fact;
  } catch {
    return fact;
  }
}

function Evidence({ items }) {
  const groups = new Map();
  for (const entry of items) {
    const key = JSON.stringify([entry.material_id, entry.page_index]);
    if (!groups.has(key)) groups.set(key, []);
    groups.get(key).push(entry);
  }
  return [...groups.entries()].map(([key, entries]) => {
    const first = entries[0];
    const summaries = [...new Set(entries.map(e => evidenceText(e.fact)).filter((text, i) => text && text !== entries[i].fact))];
    return <section key={key}><h4>{first.material_id} · 第 {first.page_index} 页</h4>
      {summaries.map(text => <p key={text}>{text}</p>)}
      <details open={!summaries.length}><summary>证据明细（{entries.length} 条）</summary>
        <ul>{entries.map((e, i) => <li key={i}><p>{e.fact}</p>
          {e.bbox && <code>区域 [{e.bbox.join(', ')}]</code>}
          {e.rule_quote && <blockquote>{e.rule_quote}</blockquote>}
        </li>)}</ul>
      </details></section>;
  });
}

export default function AuditResult({ runId }) {
  const load = useCallback(signal => api.getRun(runId, { signal }), [runId]);
  return <LoadPanel key={runId} title={'审核结果 · ' + runId} load={load}>{run => {
    const p = run.prediction || {};
    const label = run.label ?? p.label;
    const headline = run.execution_status === 'error' ? '执行失败' :
      p.applicability === 'not_applicable' ? '不适用' : labels[label] || label || '无结论';
    return <><h3>{headline}</h3>
      <p>{p.reason || p.error_code}</p>
      <p>规则 {p.rule_id} {p.rule_version} · {applicability[p.applicability] || '适用性未提供'}</p>
      <p>协议标签 <code>{label ?? '无'}</code> · 执行状态 <code>{run.execution_status}</code>
        {p.reason_code && <> · 原因代码 <code>{p.reason_code}</code></>}</p>
      <p>事实来源：人工录入<br/>版本来源：{run.artifact_origin}（内部开发版本）<br/><code>{run.artifact_version}</code></p>
      <h3>材料证据</h3>{p.evidence?.length ? <Evidence items={p.evidence}/> : <p>此次运行没有材料引用。</p>}
      <a href={routeFor('audit', run.audit_id)}>返回任务详情</a></>;
  }}</LoadPanel>;
}
