import React from 'react';
import AuditResult from './AuditResult.jsx';
import ManualAuditForm from './ManualAuditForm.jsx';

export default function AuditWorkspace({ auditId }) {
  if (!auditId) return <ManualAuditForm/>;
  return <div className="workspace">
    <section className="panel" aria-labelledby="task-title">
      <div className="panel-heading"><h2 id="task-title">任务信息</h2><span className="tag">B001 · 3.0 / 3.1</span></div>
      {auditId ? <p>任务 ID：<code>{auditId}</code></p> : <p>本页仅为新建任务骨架，尚未创建服务端任务。</p>}
      <p className="muted">{auditId ? '任务详情尚未加载。' : '后续将填写明确的规则版本、审核日期和材料登记信息。'}</p>
    </section>
    <section className="panel" aria-labelledby="facts-title">
      <div className="panel-heading"><h2 id="facts-title">人工事实录入</h2><span className="tag">待后续实现</span></div>
      <p className="empty">当前任务已创建。当前版本尚未提供审核运行结果展示。</p>
      <p className="muted">图片内容、标签和证明信息由调用者提供。系统不会自动识别图片或补猜坐标。</p>
      <button disabled aria-describedby="form-note">提交人工事实（尚未开放）</button>
      <p id="form-note" className="muted">创建任务时须同时提交完整 task 和 facts，不能先保存空白任务。</p>
    </section>
    <AuditResult/>
  </div>;
}
