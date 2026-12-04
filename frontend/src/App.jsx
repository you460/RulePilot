import React, { useEffect, useRef, useState } from 'react';
import ServiceStatus from './components/ServiceStatus.jsx';
import AuditList from './components/AuditList.jsx';
import AuditWorkspace from './components/AuditWorkspace.jsx';
import AuditResult from './components/AuditResult.jsx';
import { parseHash, routeFor } from './navigation.js';

export default function App() {
  const [route, setRoute] = useState(() => parseHash(window.location.hash));
  const [runId, setRunId] = useState('');
  const [error, setError] = useState('');
  const titleRef = useRef(null);
  useEffect(() => {
    const change = () => { setRoute(parseHash(window.location.hash)); setError(''); };
    window.addEventListener('hashchange', change);
    return () => window.removeEventListener('hashchange', change);
  }, []);
  useEffect(() => { titleRef.current?.focus(); }, [route.page, route.id]);
  const titles = { home: '人工事实审核工作台', new: '新建审核任务',
    audit: '审核任务详情', run: '运行结果', 'not-found': '页面地址无效' };
  function openRun(event) {
    event.preventDefault();
    try { window.location.hash = routeFor('run', runId.trim()); setError(''); }
    catch { setError('请输入有效的运行 ID，不包含斜杠或控制字符。'); }
  }
  return <div className="shell">
    <a className="skip-link" href="#content" onClick={event => { event.preventDefault(); titleRef.current?.focus(); }}>跳到主要内容</a>
    <header className="topbar">
      <a className="brand" href="#/audits"><span className="brand-mark">RP</span>RulePilot</a>
      <span className="mode">人工事实输入 · MANUAL</span>
    </header>
    <ServiceStatus/>
    <div className="workbench">
      <aside className="sidebar">
        <nav aria-label="审核工作台导航">
          <a href="#/audits" aria-current={route.page === 'home' ? 'page' : undefined}>审核任务首页</a>
          <a href="#/audits/new" aria-current={route.page === 'new' ? 'page' : undefined}>新建任务页面</a>
        </nav>
        <form onSubmit={openRun} className="run-lookup">
          <label htmlFor="run-id">已知运行 ID</label>
          <input id="run-id" value={runId} onChange={event => setRunId(event.target.value)}
            maxLength={256} required aria-describedby="run-help run-error"/>
          <small id="run-help">仅打开结果页面；本阶段不请求运行数据。</small>
          <button type="submit">打开运行结果页</button>
          <p id="run-error" role="alert">{error}</p>
        </form>
        <p className="muted">当前没有图片识别、上传或预览功能。</p>
      </aside>
      <main id="content" className="content">
        <div className="page-heading"><p className="eyebrow">RULEPILOT / 审核工作台 V1</p>
          <h1 ref={titleRef} tabIndex={-1}>{titles[route.page]}</h1>
          <p className="muted">人工提供事实，规则执行判断，来源引用保留。</p>
        </div>
        {route.page === 'home' && <><AuditList/><AuditResult/></>}
        {route.page === 'new' && <AuditWorkspace/>}
        {route.page === 'audit' && <AuditWorkspace auditId={route.id}/>}
        {route.page === 'run' && <AuditResult runId={route.id}/>}
        {route.page === 'not-found' && <section className="panel"><p>无法识别该页面地址，没有发起业务请求。</p><a href="#/audits">返回任务首页</a></section>}
      </main>
    </div>
    <footer>人工事实任务创建已开放 / 本阶段不执行审核、不加载审核结果</footer>
  </div>;
}
