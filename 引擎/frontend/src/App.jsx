import React, { useEffect, useRef, useState } from 'react';
import ResultCompare from './components/ResultCompare.jsx';
import PluginBatches from './components/PluginBatches.jsx';
import SingleBuild from './components/SingleBuild.jsx';
import RuleBatches from './components/RuleBatches.jsx';
import ReleaseSelection from './components/ReleaseSelection.jsx';
import RuleImport from './components/RuleImport.jsx';
import EvidenceBrowser from './components/EvidenceBrowser.jsx';
import ServiceStatus from './components/ServiceStatus.jsx';
import AuditList from './components/AuditList.jsx';
import AuditWorkspace from './components/AuditWorkspace.jsx';
import AuditResult from './components/AuditResult.jsx';
import { parseHash, routeFor } from './navigation.js';

import ImageReview from './components/ImageReview.jsx';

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
  const titles = { imageReview:'图片自动审核', releases:'版本发布', batches:'进阶构建批次', compare:'结果对比', plugins:'评估插件', build: '单条规则构建', rules: '进阶规则库', evidence: '正式预测证据', home: '人工事实审核工作台', new: '新建审核任务',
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
      <span className="mode">{route.page === 'imageReview' ? '图片审核' : ['compare','plugins','releases'].includes(route.page) ? '本机评估与发布' : ['build','batches'].includes(route.page) ? '本机 CLI 构建' : route.page === 'evidence' ? '正式 infer 输出' : route.page === 'rules' ? '本地规则原文' : '人工事实输入 · MANUAL'}</span>
    </header>
    {route.page !== 'rules' && <ServiceStatus/>}
    <div className="workbench">
      <aside className="sidebar">
        <nav aria-label="审核工作台导航">
          <a href="#/image-review" aria-current={route.page === 'imageReview' ? 'page' : undefined}>图片自动审核</a>
          <a href="#/audits" aria-current={route.page === 'home' ? 'page' : undefined}>审核任务首页</a>
          <a href="#/audits/new" aria-current={route.page === 'new' ? 'page' : undefined}>新建任务页面</a>
          <a href="#/evidence" aria-current={route.page === 'evidence' ? 'page' : undefined}>正式预测证据</a>
          <a href="#/build" aria-current={route.page === 'build' ? 'page' : undefined}>单条规则构建</a>
          <a href="#/batches" aria-current={route.page === 'batches' ? 'page' : undefined}>进阶构建批次</a>
          <a href="#/releases" aria-current={route.page === 'releases' ? 'page' : undefined}>版本发布</a>
          <a href="#/compare" aria-current={route.page === 'compare' ? 'page' : undefined}>结果对比</a>
          <a href="#/plugins" aria-current={route.page === 'plugins' ? 'page' : undefined}>评估插件</a>
          <a href="#/rules" aria-current={route.page === 'rules' ? 'page' : undefined}>进阶规则库</a>
        </nav>
        <form onSubmit={openRun} className="run-lookup">
          <label htmlFor="run-id">已知运行 ID</label>
          <input id="run-id" value={runId} onChange={event => setRunId(event.target.value)}
            maxLength={256} required aria-describedby="run-help run-error"/>
          <small id="run-help">输入运行 ID 可查看已保存的结果。</small>
          <button type="submit">打开运行结果页</button>
          <p id="run-error" role="alert">{error}</p>
        </form>
        
      </aside>
      <main id="content" className="content">
        <div className="page-heading"><p className="eyebrow">RULEPILOT / 审核工作台 V1</p>
          <h1 ref={titleRef} tabIndex={-1}>{titles[route.page]}</h1>
          {!['imageReview','compare','plugins','build','batches','releases','evidence','rules'].includes(route.page) && <p className="muted">人工提供事实，规则执行判断，来源引用保留。</p>}
        </div>
        {route.page === 'imageReview' && <ImageReview/>}
        {route.page === 'compare' && <ResultCompare/>}
        {route.page === 'plugins' && <PluginBatches batchId={route.id}/>}
        {route.page === 'build' && <SingleBuild/>}
        {route.page === 'batches' && <RuleBatches key={route.id || 'list'} batchId={route.id}/>}
        {route.page === 'releases' && <ReleaseSelection/>}
        {route.page === 'rules' && <RuleImport/>}
        {route.page === 'evidence' && <EvidenceBrowser/>}
        {route.page === 'home' && <AuditList/>}
        {route.page === 'new' && <AuditWorkspace/>}
        {route.page === 'audit' && <AuditWorkspace auditId={route.id}/>}
        {route.page === 'run' && <AuditResult runId={route.id}/>}
        {route.page === 'not-found' && <section className="panel"><p>无法识别该页面地址，没有发起业务请求。</p><a href="#/audits">返回任务首页</a></section>}
      </main>
    </div>
    <footer>RulePilot · {route.page === 'imageReview' ? '图片审核' : ['compare','plugins','releases'].includes(route.page) ? '本机评估与发布' : ['build','batches'].includes(route.page) ? '本机 CLI 构建' : route.page === 'rules' ? '本地规则库' : route.page === 'evidence' ? '正式预测证据' : '本机人工审核'}</footer>
  </div>;
}
