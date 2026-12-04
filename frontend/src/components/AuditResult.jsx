import React from 'react';

export default function AuditResult({ runId }) {
  return <section className="panel" aria-labelledby="result-title">
    <div className="panel-heading"><h2 id="result-title">审核结果</h2><span className="tag">未加载结果</span></div>
    {runId && <p>运行 ID：<code>{runId}</code></p>}
    <p className="empty">{runId ? '运行结果页面已定位；本阶段尚未请求或展示该运行数据。' : '当前没有已加载的运行结果。'}</p>
    <p className="muted">未加载不等于未审核，也不代表通过、拒绝或执行失败。</p>
    <div className="result-slots" aria-label="后续结果展示区域">
      <span>执行状态与结论</span><span>规则理由与 Finding</span><span>人工事实与来源引用</span>
    </div>
  </section>;
}
