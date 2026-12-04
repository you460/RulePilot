import React from 'react';

export default function AuditList() {
  return <section className="panel" aria-labelledby="history-title">
    <div className="panel-heading"><h2 id="history-title">历史任务</h2><span className="tag">尚未加载</span></div>
    <p className="empty">本阶段尚未接入任务列表展示，没有加载历史任务数据。</p>
    <p className="muted">不能据此判断数据库中是否已有任务。完整历史运行列表不在当前后端接口范围内。</p>
    <a className="button" href="#/audits/new">新建任务页面</a>
  </section>;
}
