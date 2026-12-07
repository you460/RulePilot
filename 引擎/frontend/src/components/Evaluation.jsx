import React, { useEffect, useState } from 'react';
import { dateText, download, labels, request, scopes } from '../reviewData.js';
import PluginBatches from './PluginBatches.jsx';
import ReleaseSelection from './ReleaseSelection.jsx';
import ResultCompare from './ResultCompare.jsx';
import EvidenceBrowser from './EvidenceBrowser.jsx';
const percent = (n) =>
  n == null
    ? '—'
    : new Intl.NumberFormat('zh-CN', {
        style: 'percent',
        maximumFractionDigits: 2,
      }).format(n);
function PublicRun() {
  const [data, setData] = useState(null),
    [error, setError] = useState(''),
    [starting, start] = useState(false),
    [revision, reload] = useState(0),
    [filter, choose] = useState('scope');
  useEffect(() => {
    let active = true,
      timer;
    async function refresh() {
      try {
        const v = await request('/public-evaluation');
        if (active) {
          setData(v);
          setError('');
          if (v.running) timer = setTimeout(refresh, 3500);
        }
      } catch (e) {
        if (active) setError(e.message);
      }
    }
    refresh();
    return () => {
      active = false;
      clearTimeout(timer);
    };
  }, [revision]);
  async function run() {
    start(true);
    try {
      const job = await request('/public-evaluation', { method: 'POST' });
      setData((d) => ({ ...d, running: job.id }));
      reload((n) => n + 1);
    } catch (e) {
      setError(e.message);
    } finally {
      start(false);
    }
  }
  const r = data?.report,
    m = r?.metrics,
    groups = new Map();
  for (const row of r?.rows || []) {
    const k =
      filter === 'scope'
        ? row.rule_id === 'B001'
          ? '基础规则 · ' + row.rule_version
          : '进阶规则'
        : row.rule_id + ' · ' + row.rule_version;
    const g = groups.get(k) || { total: 0, correct: 0 };
    g.total++;
    g.correct += Number(row.joint_correct);
    groups.set(k, g);
  }
  const wrong = r?.rows.filter((row) => !row.joint_correct) || [];
  return (
    <article className="sheet eval">
      <header className="sheet-head">
        <h2>公开开发集评测</h2>
        <button
          className="primary push"
          disabled={starting || !!data?.running || !data}
          onClick={run}
        >
          {data?.running ? '评测进行中…' : '运行公开集评测'}
        </button>
      </header>
      <section>
        <p className="muted">
          {r
            ? '报告完成于 ' + dateText(r.completed_at)
            : '运行后显示当前规则在公开任务上的表现。'}
          {data?.running && '　后台正在处理新批次，可离开本页。'}
        </p>
        {(error || data?.error) && (
          <p role="alert">
            {error || data.error}{' '}
            <button onClick={() => reload((n) => n + 1)}>刷新</button>
          </p>
        )}
        {m && (
          <>
            <div className="metrics">
              {[
                ['联合正确', m.correct + ' / ' + m.all],
                ['联合准确率', percent(m.accuracy)],
                ['机器审核率', percent(m.machine_review_rate)],
                ['机器审核准确率', percent(m.machine_accuracy)],
                ['质量分 Q', m.quality?.toFixed(3)],
              ].map(([k, v]) => (
                <div key={k}>
                  <small>{k}</small>
                  <strong>{v}</strong>
                </div>
              ))}
            </div>
            <p className="muted">
              联合正确要求审核标签与适用性均匹配参考答案。
            </p>
          </>
        )}
      </section>
      {r && (
        <>
          <section>
            <div className="line">
              <h3>分组表现</h3>
              <select
                aria-label="评测分组"
                className="push"
                value={filter}
                onChange={(e) => choose(e.target.value)}
              >
                <option value="scope">按任务类型</option>
                <option value="rule">按审核规则</option>
              </select>
            </div>
            <table>
              <thead>
                <tr>
                  <th>范围</th>
                  <th>联合正确 / 总数</th>
                  <th>联合准确率</th>
                </tr>
              </thead>
              <tbody>
                {[...groups.entries()].sort().map(([k, v]) => (
                  <tr key={k}>
                    <th>{k}</th>
                    <td>
                      {v.correct} / {v.total}
                    </td>
                    <td>
                      <span className="bar">
                        <i style={{ width: percent(v.correct / v.total) }} />
                      </span>
                      {percent(v.correct / v.total)}
                    </td>
                  </tr>
                ))}
              </tbody>
            </table>
          </section>
          <section>
            <h3>证据核验</h3>
            <p>
              合法引用 {r.evidence.valid_references} /{' '}
              {r.evidence.evidence_count} 条。语义核验中，支持{' '}
              {r.evidence.supported} 条，冲突 {r.evidence.contradicted} 条，未知{' '}
              {r.evidence.unknown} 条，未核验 {r.evidence.unverified} 条。
            </p>
          </section>
          <section>
            <h3>
              错误样本 <small>{wrong.length} 条</small>
            </h3>
            {wrong.length ? (
              wrong.map((row) => (
                <details key={row.audit_unit_id}>
                  <summary>
                    {row.rule_id} · {row.audit_unit_id}
                  </summary>
                  <p>
                    预期 {labels[row.expected]} / {scopes[row.expected_scope]}
                    ，实际 {labels[row.outcome] || row.outcome} /{' '}
                    {scopes[row.applicability] || '未知'}。
                  </p>
                  <p>
                    {row.reason || row.error_code} {row.issues.join('、')}
                  </p>
                </details>
              ))
            ) : (
              <p>本批次无错例。</p>
            )}
            <button onClick={() => download(r, '公开评测-' + r.id + '.json')}>
              导出本次评测
            </button>
          </section>
        </>
      )}
    </article>
  );
}
function Replay() {
  const [rows, set] = useState([]),
    [error, fail] = useState('');
  useEffect(() => {
    request('/workbench/feedback-replay')
      .then(set)
      .catch((e) => fail(e.message));
  }, []);
  return (
    <article className="sheet pad">
      <h2>反馈修正与保护集回归</h2>
      <p className="muted">独立回归 · 受控旧策略</p>
      {error && <p role="alert">{error}</p>}
      {!rows.length && !error && <p>本工作区尚无已登记的独立回归结果。</p>}
      {rows.map((r) => (
        <section key={r.candidate}>
          <div className="line">
            <h3>候选版本 {r.candidate.slice(0, 8)}</h3>
            <span className={'badge ' + (r.gate.eligible ? 'pass' : 'reject')}>
              {r.gate.eligible ? '通过发布门槛' : '被保护门槛拦截'}
            </span>
          </div>
          <table>
            <thead>
              <tr>
                <th>数据集</th>
                <th>基线正确</th>
                <th>候选正确</th>
                <th>新增错误</th>
              </tr>
            </thead>
            <tbody>
              {['repair', 'protection'].map((k) => (
                <tr key={k}>
                  <th>{k === 'repair' ? '反馈集' : '保护集'}</th>
                  <td>
                    {r.gate[k].baseline_correct} / {r.gate[k].all}
                  </td>
                  <td>
                    {r.gate[k].candidate_correct} / {r.gate[k].all}
                  </td>
                  <td>{r.gate[k].new_wrong}</td>
                </tr>
              ))}
            </tbody>
          </table>
          {Array.from(new Set(r.decisions.map(d =>
            d.feedback + '（' + (labels[d.before] || '无结论') + ' → ' + (labels[d.after] || '未试运行') + '）。' + d.reason
          ))).map(summary => <p key={summary}>{summary}</p>)}
        </section>
      ))}
    </article>
  );
}
export default function Evaluation({ tab = 'public', id }) {
  const tabs = {
    public: '公开评测',
    compare: '版本对比',
    feedback: '反馈与发布',
    plugins: '插件评测',
    evidence: '预测证据',
  };
  return (
    <>
      <nav className="tabs" aria-label="评测功能">
        {Object.entries(tabs).map(([k, v]) => (
          <a
            aria-current={k === tab ? 'page' : undefined}
            key={k}
            href={'#/evaluation/' + k}
          >
            {v}
          </a>
        ))}
      </nav>
      {tab === 'public' ? (
        <PublicRun />
      ) : tab === 'plugins' ? (
        <PluginBatches batchId={id} />
      ) : tab === 'compare' ? (
        <ResultCompare />
      ) : tab === 'evidence' ? (
        <EvidenceBrowser />
      ) : (
        <>
          <Replay />
          <ReleaseSelection />
        </>
      )}
    </>
  );
}
