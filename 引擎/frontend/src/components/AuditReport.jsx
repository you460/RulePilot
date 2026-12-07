import React, { useRef, useState } from 'react';
import { PageImage } from './EvidenceBrowser.jsx';
import Icon from './Icon.jsx';
import Preview from './Preview.jsx';
import {
  dateText,
  download,
  factText,
  labels,
  modes,
  roles,
  scopes,
  summarizeDeclared,
} from '../reviewData.js';

const sections = [
  '审核结论',
  '商品信息识别',
  '规则核验',
  '图片证据',
  '审核执行过程',
  '原始审核结果',
];
function Heading({ n, children }) {
  return (
    <h3 className="section-title">
      <span>{String(n).padStart(2, '0')}</span>
      {children || sections[n - 1]}
    </h3>
  );
}
export function Badge({ label }) {
  return (
    <span className={'badge ' + (label || 'error')}>
      {labels[label] ||
        { unknown: '待确认', conflict: '冲突', satisfied: '满足要求' }[label] ||
        label ||
        '执行失败'}
    </span>
  );
}
const itemNames = {
  tag_not_allowed_at_size: '标签载体',
  void_state_unknown: '作废状态',
  inspection_incomplete: '材料完整性',
  active_label_required: '有效标签',
  label_carrier: '标签载体',
  model_absent: '包装型号',
  all_requirements_met: '综合核验',
};
const valueNames = {
  model: '型号',
  material_number: '材料编号',
  covered_models: '覆盖型号',
  start_date: '有效起始日',
  end_date: '有效截止日',
};
function extracted(facts) {
  return [...(facts?.labels || []), ...(facts?.certificates || [])].flatMap(
    (record) =>
      Object.entries(valueNames).flatMap(([key, name]) => {
        const raw = record[key],
          value = Array.isArray(raw) ? raw.join('、') : raw?.value;
        return value != null && value !== ''
          ? [
              {
                name,
                value,
                ref: record.field_sources?.[key]?.[0] || record.sources?.[0],
              },
            ]
          : [];
      }),
  );
}
function findingValues(finding, facts) {
  if (!facts) return '';
  const records = [...(facts.labels || []), ...(facts.certificates || [])];
  const carriers = { fixed_tag: '固定附签', outer_package: '外包装' };
  const values = new Set();
  for (const source of finding.sources || []) {
    const record = records.find(item => item.record_id === source.record_id);
    if (!record) continue;
    const key = source.field;
    if (key === 'carrier' && carriers[record.carrier]) {
      values.add(carriers[record.carrier]);
    } else if (valueNames[key]) {
      const value = Array.isArray(record[key]) ? record[key].join('、') : record[key]?.value;
      if (value) values.add(value);
    }
  }
  return [...values].join('、');
}

function checks(result) {
  const p = result.prediction,
    trace = result.trace_record,
    diag = trace?.diagnostic || result.internal_report;
  const findings = diag?.findings || [],
    refs = p.evidence || [],
    meta = result.task?.metadata || {};
  const whole = summarizeDeclared(meta);
  if (!findings.length)
    return [
      {
        name: result.rule_title || p.rule_id,
        declared: whole,
        read: p.reason || p.error_code,
        requirement:
          refs.find((r) => r.rule_quote)?.rule_quote || result.rule_text,
        status: p.label,
        ref: refs.find((r) => r.bbox) || refs[0],
      },
    ];
  return findings.map((f) => {
    const field = f.sources?.[0]?.field;
    const declared =
      ['label_carrier', 'tag_not_allowed_at_size', 'label_placement'].includes(
        f.code,
      ) && meta.package_longest_edge_mm != null
        ? meta.package_longest_edge_mm + ' 毫米'
        : field === 'model' || field === 'covered_models'
          ? meta.declared_model
          : field === 'start_date' || field === 'end_date'
            ? result.task?.review_date
            : null;
    return {
      name:
        itemNames[f.code] ||
        valueNames[field] ||
        '规则条款 ' + (f.clause || ''),
      declared: declared || '—',
      read: findingValues(f, trace?.facts || result.facts) || f.reason,
      requirement: f.rule_quote,
      status: f.outcome,
      ref: f.sources?.[0] || refs.find((r) => r.fact.startsWith(f.code + ':')),
    };
  });
}

export default function AuditReport({ result, pages = [], busy = false }) {
  const [selected, select] = useState(0),
    [extra, setExtra] = useState(null);
  const anchor = useRef(null);
  if (!result)
    return (
      <article className="sheet empty-report">
        <header className="sheet-head">
          <Icon name="report" />
          <h2>商品审核报告</h2>
        </header>
        {pages.length ? (
          <div className="pending-materials">
            <div className="line">
              <h3>待审材料</h3>
              <small className="push">
                {busy ? '审核中…' : pages.length + ' 页'}
              </small>
            </div>
            <div className="proofs">
              {pages.map((p, i) => (
                <figure key={i}>
                  <Preview file={p.file} />
                  <figcaption>
                    {roles[p.role]} · 第 {p.page_index} 页
                  </figcaption>
                </figure>
              ))}
            </div>
          </div>
        ) : (
          <div className="blank-sheet">
            <div className="paper-icon">
              <Icon name="report" size={46} />
            </div>
            <h3>等待提交审核</h3>
          </div>
        )}
      </article>
    );
  const p = result.prediction,
    refs = p.evidence || [],
    trace = result.trace_record,
    observations = trace?.observations || [];
  const values = extracted(trace?.facts || result.facts);
  const annotation = result.annotation;
  const choices = [...refs];
  if (annotation?.row?.bbox)
    choices.push({
      ...annotation.target,
      ...annotation.row,
      fact: annotation.target.target,
    });
  const preferred = choices.findIndex(
    (r) => r.bbox && r.fact.startsWith(p.reason_code + ':'),
  );
  const index =
    selected === 0
      ? preferred >= 0
        ? preferred
        : Math.max(
            0,
            choices.findIndex((r) => r.bbox),
          )
      : selected - 1;
  const at = extra || choices[index];
  const matched =
    result.task?.materials?.findIndex(
      (m) =>
        m.material_id === at?.material_id && m.page_index === at?.page_index,
    ) ?? -1;
  function locate(ref) {
    if (!ref) return;
    const n = choices.findIndex(
      (x) =>
        x.material_id === ref.material_id &&
        x.page_index === ref.page_index &&
        JSON.stringify(x.bbox) === JSON.stringify(ref.bbox),
    );
    setExtra(n < 0 ? ref : null);
    if (n >= 0) select(n + 1);
    requestAnimationFrame(() => {
      anchor.current?.scrollIntoView({ block: 'start' });
      anchor.current?.focus({ preventScroll: true });
    });
  }
  const trail = [
    result.task && '已登记 ' + result.task.materials.length + ' 页材料',
    observations.length > 0 &&
      '已取得 ' +
        observations.length +
        ' 页材料的观察记录，其中 ' +
        observations.filter((o) => o.ocr?.lines?.length).length +
        ' 页返回识别文本',
    values.length > 0 && '提取到 ' + values.length + ' 个有值的标签或证明字段',
    p.execution_status === 'completed' &&
      '规则执行完成，返回' + (labels[p.label] || p.label),
    refs.length > 0 &&
      '判定引用 ' +
        refs.length +
        ' 条证据，其中 ' +
        refs.filter((r) => r.bbox).length +
        ' 条带区域坐标',
    result.route &&
      '识别路径为' +
        (modes[result.route.source] || result.route.source) +
        '，本次模型请求 ' +
        result.route.calls +
        ' 次' +
        (result.route.fallback ? '，已回退本机识别' : ''),
    result.reviewed_pages?.length > 0 &&
      '复核采纳 ' + result.reviewed_pages.length + ' 页缓存答卷',
    annotation && (annotation.row ? '已返回字段标注' : '字段标注未完成'),
  ].filter(Boolean);
  return (
    <article className="sheet report">
      <header className="sheet-head">
        <Icon name="report" />
        <h2>商品审核报告</h2>
        {result.cache_hit && <span className="tag">缓存命中</span>}
        <span className="push muted">
          {result.created_at && dateText(result.created_at)}
        </span>
      </header>
      <section>
        <Heading n={1} />
        <div className={'verdict ' + (p.label || 'error')}>
          <div className="line">
            <Badge label={p.label} />
            <span>{scopes[p.applicability] || p.applicability}</span>
            <b className="push">
              {p.rule_id} · {p.rule_version}
            </b>
          </div>
          <h4>{result.rule_title || '审核判定'}</h4>
          <p>
            {(p.reason || p.error_code || '')
              .split('; ')
              .map((part) => part.replace(/^(?:B001|总则)\.\d+: /, ''))
              .join(' ')}
          </p>
        </div>
      </section>
      <section>
        <Heading n={2} />
        {values.length > 0 &&
          result.task?.materials.map((m) => {
            const group = values.filter(
              (v) =>
                v.ref?.material_id === m.material_id &&
                v.ref?.page_index === m.page_index,
            );
            if (!group.length) return null;
            return (
              <div className="fact-group" key={m.material_id}>
                <h4>
                  <Icon name="image" size={14} />
                  {roles[m.role] || m.role}
                  <small>第 {m.page_index} 页</small>
                </h4>
                <dl className="facts">
                  {group.map((v, i) => (
                    <div key={i}>
                      <dt>{v.name}</dt>
                      <dd>
                        <button
                          className="text-btn"
                          onClick={() =>
                            locate({ ...v.ref, fact: v.name + ' ' + v.value })
                          }
                        >
                          {v.value}
                        </button>
                      </dd>
                    </div>
                  ))}
                </dl>
              </div>
            );
          })}
        {!values.length &&
          refs
            .filter((r) => r.bbox && !r.fact.startsWith('Supplied '))
            .slice(0, 6)
            .map((r, i) => (
              <p key={i}>
                <button className="text-btn" onClick={() => locate(r)}>
                  {factText(r.fact)}
                </button>
              </p>
            ))}
        {observations.map((o, i) => (
          <details key={i}>
            <summary>
              {roles[o.material?.role] || '材料'} · 第 {o.material?.page_index}{' '}
              页识别文本
            </summary>
            <p className="preserve">
              {o.ocr?.lines?.map((l) => l.text).join('\n') ||
                '该页没有返回识别文本。'}
            </p>
          </details>
        ))}
        {!values.length && !observations.length && (
          <p>
            {result.input_mode === 'manual'
              ? '本条记录使用人工录入事实。'
              : '本次没有返回逐页识别文本。'}
          </p>
        )}
        {annotation && (
          <p>
            {annotation.target.target} ·{' '}
            {annotation.row?.value ??
              (annotation.error ? '未能确认该行文字' : '不可读')}
          </p>
        )}
      </section>
      <section>
        <Heading n={3} />
        <div className="table-scroll">
          <table>
            <thead>
              <tr>
                {[
                  '核验项目',
                  '申报信息',
                  '识别结果',
                  '规则要求',
                  '核验结果',
                ].map((x) => (
                  <th key={x}>{x}</th>
                ))}
              </tr>
            </thead>
            <tbody>
              {checks(result).map((row, i) => (
                <tr key={i}>
                  <th>
                    {row.ref ? (
                      <button
                        className="text-btn"
                        onClick={() => locate(row.ref)}
                      >
                        {row.name}
                      </button>
                    ) : (
                      row.name
                    )}
                  </th>
                  <td>{row.declared}</td>
                  <td>{row.read}</td>
                  <td>
                    {row.requirement?.length > 85 ? (
                      <details>
                        <summary>查看条款</summary>
                        {row.requirement}
                      </details>
                    ) : (
                      row.requirement || '见规则原文'
                    )}
                  </td>
                  <td>
                    {row.status ? <Badge label={row.status} /> : '未单列'}
                  </td>
                </tr>
              ))}
            </tbody>
          </table>
        </div>
      </section>
      <section ref={anchor} tabIndex={-1}>
        <Heading n={4} />
        {at ? (
          <>
            <select
              aria-label="引用证据"
              value={extra ? 'extra' : index}
              onChange={(e) => {
                setExtra(null);
                select(Number(e.target.value) + 1);
              }}
            >
              {extra && <option value="extra">已定位的字段证据</option>}
              {choices.map((r, i) => (
                <option key={i} value={i}>
                  证据 {i + 1} · {r.material_id} · 第 {r.page_index} 页
                  {r.bbox ? ' · 区域' : ' · 整页'}
                </option>
              ))}
            </select>
            <p>{factText(at.fact)}</p>
            {matched >= 0 && pages[matched]?.file ? (
              <PageImage
                key={matched}
                file={pages[matched].file}
                box={at.bbox}
                material={result.task.materials[matched]}
              />
            ) : (
              <p className="muted">记录中没有保存这页原图。</p>
            )}
          </>
        ) : (
          <p className="muted">本次判定没有引用材料页。</p>
        )}
      </section>
      <section>
        <Heading n={5} />
        <ol className="timeline">
          {trail.map((s) => (
            <li key={s}>{s}</li>
          ))}
        </ol>
      </section>
      <section>
        <details>
          <summary>06　原始审核结果</summary>
          <div className="actions">
            <button
              onClick={() =>
                download(p, 'prediction-' + p.audit_unit_id + '.jsonl')
              }
            >
              导出协议结果
            </button>
            <button
              onClick={() =>
                download(result, 'review-' + p.audit_unit_id + '.json')
              }
            >
              导出完整报告
            </button>
            {annotation?.row && (
              <button
                onClick={() => download(annotation.row, 'annotation.jsonl')}
              >
                导出标注
              </button>
            )}
          </div>
          <pre>{JSON.stringify(result, null, 2)}</pre>
        </details>
      </section>
    </article>
  );
}
