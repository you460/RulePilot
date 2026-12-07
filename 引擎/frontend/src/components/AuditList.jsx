import React, { useCallback, useState } from 'react';
import { api } from '../api.js';
import { routeFor } from '../navigation.js';
import LoadPanel from './LoadPanel.jsx';

export default function AuditList() {
  const [offset, setOffset] = useState(0);
  const limit = 50;
  const load = useCallback(signal => api.listAudits({ limit, offset }, { signal }), [offset]);
  return <><a className="button" href="#/audits/new">新建任务页面</a>
    <LoadPanel key={offset} title="历史任务" load={load}>{({ items }) => <>
      {items.length ? <ul>{items.map(a => <li key={a.audit_id}>
        <a href={routeFor('audit', a.audit_id)}>{a.audit_unit_id} · {a.rule_id} {a.rule_version}</a>　{a.review_date}
      </li>)}</ul> : <p>{offset ? '本页没有更多任务。' : '尚无审核任务。'}</p>}
      {offset > 0 && <button onClick={() => setOffset(offset - limit)}>上一页</button>}
      {items.length === limit && <button onClick={() => setOffset(offset + limit)}>下一页</button>}
    </>}</LoadPanel></>;
}
