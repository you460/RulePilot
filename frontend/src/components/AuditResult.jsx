import React, { useCallback } from 'react';
import { api } from '../api.js';
import { routeFor } from '../navigation.js';
import LoadPanel from './LoadPanel.jsx';

export default function AuditResult({ runId }) {
  const load = useCallback(signal => api.getRun(runId, { signal }), [runId]);
  return <LoadPanel key={runId} title={'审核结果 · ' + runId} load={load}>{run => {
    const p = run.prediction;
    return <><p><strong>{run.label ?? '无结论'}</strong> · {run.execution_status} · {p.rule_id} {p.rule_version}</p>
      <p>{p.reason_code}　{p.reason}</p>
      <p>事实来源：人工录入<br/>版本来源：{run.artifact_origin}（内部开发版本）<br/><code>{run.artifact_version}</code></p>
      <h3>材料证据</h3>{p.evidence?.length ? <ul>{p.evidence.map((e, i) =>
        <li key={i}><strong>{e.material_id} · 第 {e.page_index} 页</strong> {e.fact}
          {e.bbox && <code> [{e.bbox.join(', ')}]</code>}</li>)}</ul> : <p>此次运行没有材料引用。</p>}
      <a href={routeFor('audit', run.audit_id)}>返回任务详情</a></>;
  }}</LoadPanel>;
}
