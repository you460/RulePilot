import React, { useEffect, useState } from 'react';
import ImageReview from './components/ImageReview.jsx';
import History from './components/History.jsx';
import RuleLibrary from './components/RuleLibrary.jsx';
import Evaluation from './components/Evaluation.jsx';
import ServiceStatus from './components/ServiceStatus.jsx';
import ManualAuditForm from './components/ManualAuditForm.jsx';
import Icon from './components/Icon.jsx';

const pages = {
  review: '在线审核',
  history: '审核记录',
  rules: '规则库',
  evaluation: '评测中心',
};
function locationState() {
  const [first, second, id] = location.hash.replace(/^#\/?/, '').split('/');
  if (!first || first === 'image-review') return { page: 'review' };
  if (first === 'audits' || first === 'runs')
    return { page: 'history', id: second, manual: second === 'new' };
  if (!Object.hasOwn(pages, first)) return { page: 'unknown' };
  return { page: first, tab: second, id: first === 'history' ? second : id };
}
export default function App() {
  const [route, setRoute] = useState(locationState),
    [restore, setRestore] = useState(null);
  useEffect(() => {
    const change = () => {
      setRoute(locationState());
      window.scrollTo(0, 0);
    };
    window.addEventListener('hashchange', change);
    return () => window.removeEventListener('hashchange', change);
  }, []);
  function restoreRecord(d) {
    setRestore({ ...d, token: crypto.randomUUID() });
    location.hash = '#/review';
  }
  function openRuleInReview(ruleId, version) {
    setRestore({
      submission: { rule_id: ruleId, version: version || '3.0', metadata: {} },
      pages: [],
      token: crypto.randomUUID(),
    });
    location.hash = '#/review';
  }
  const page = route.page;
  return (
    <>
      <a
        href="#main"
        className="skip"
        onClick={(e) => {
          e.preventDefault();
          document.querySelector('main').focus();
        }}
      >
        跳到工作区
      </a>
      <header className="mast">
        <div className="mast-inner">
          <a className="brand" href="#/review">
            <span className="brand-mark">
              <Icon name="review" size={25} />
            </span>
            <span>
              <b>RulePilot</b>
              <small>AI 商品合规审核官</small>
            </span>
          </a>
          <nav aria-label="主导航">
            {Object.entries(pages).map(([k, title]) => (
              <a
                key={k}
                href={'#/' + k}
                aria-current={page === k ? 'page' : undefined}
              >
                <Icon name={k} />
                {title}
              </a>
            ))}
          </nav>
          <ServiceStatus />
        </div>
      </header>
      <main id="main" tabIndex={-1}>
        <div className="page-heading">
          <h1>{pages[page] || '页面不存在'}</h1>
        </div>
        <div hidden={page !== 'review'}>
          <ImageReview key={restore?.token || 'new'} restore={restore} />
        </div>
        {page === 'history' && (
          <>
            <History
              key={route.id}
              initialId={route.id}
              onRestore={restoreRecord}
            />
            <details className="manual-tools" open={route.manual || undefined}>
              <summary>人工事实审核</summary>
              <ManualEntry />
            </details>
          </>
        )}
        {page === 'rules' && (
          <RuleLibrary
            batchId={route.tab === 'batches' ? route.id : null}
            onReviewRule={openRuleInReview}
          />
        )}
        {page === 'evaluation' && (
          <Evaluation tab={route.tab || 'public'} id={route.id} />
        )}
        {page === 'unknown' && <a href="#/review">返回在线审核</a>}
      </main>
    </>
  );
}
function ManualEntry() {
  const [open, set] = useState(false);
  return open ? (
    <ManualAuditForm />
  ) : (
    <button onClick={() => set(true)}>录入人工事实</button>
  );
}
