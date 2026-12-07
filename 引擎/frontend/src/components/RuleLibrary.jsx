import React, { useEffect, useState } from 'react';
import { request, fields, onlineRules, roles } from '../reviewData.js';
import { currentSetting } from '../workspaceSettings.js';
import { unpackRules } from '../ruleStorage.js';
import RuleImport from './RuleImport.jsx';
import SingleBuild from './SingleBuild.jsx';
import RuleBatches from './RuleBatches.jsx';
import Icon from './Icon.jsx';

const materialNames = {
  ...roles,
  product_photos: '商品实拍图',
  listing_images: '商品展示图',
};
function Detail({ item, batchId }) {
  const { record: r, executor, imported } = item,
    basic = r.rule_id === 'B001';
  const text = r.rule_text.split(/\n+/).filter(Boolean);
  const names =
    r.required_metadata ||
    r.rule_text.match(/\b(?:declared|package|old)_[a-z_]+\b/g) ||
    [];
  const ways = executor
    ? onlineRules.includes(r.rule_id)
      ? '在线图片审核、批量审核'
      : '批量审核'
    : '仅供查阅';
  return (
    <article className="sheet rule-detail">
      <header className="sheet-head">
        <Icon name="rules" />
        <h2>规则详情</h2>
        <span className="push code">{r.rule_id}</span>
      </header>
      <section>
        <div className="line muted">
          {r.rule_family || '基础规则'}
          <span className="push tag">版本 {r.version}</span>
        </div>
        <h2 className="rule-name">{r.title}</h2>
        <dl className="spec">
          <dt>执行方式</dt>
          <dd>{ways}</dd>
          <dt>材料范围</dt>
          <dd>
            {r.material_role_candidates
              ?.map((k) => materialNames[k] || k)
              .join('、') || '按原文要求提交'}
            {r.material_note && <small>{r.material_note}</small>}
          </dd>
          <dt>核验内容</dt>
          <dd>
            {basic ? '包装型号、材料编号、证明覆盖型号和有效期' : r.title}
          </dd>
          {!!names.length && (
            <>
              <dt>申报字段</dt>
              <dd>
                {[...new Set(names)].map((k) => fields[k] || k).join('、')}
              </dd>
            </>
          )}
          <dt>适用条件</dt>
          <dd>
            {basic
              ? '练习市场 Q，申报为可充电桌面灯。'
              : r.rule_text.includes('，') &&
                  /^(所有|当|若|对于|适用)/.test(r.rule_text)
                ? r.rule_text.split('，')[0]
                : '按下方条款核验。'}
          </dd>
        </dl>
        {r.change_note && <p className="note">{r.change_note.split('；')[0]}</p>}
      </section>
      <section>
        <h3>判定要求</h3>
        {basic ? <>
          <ul className="requirements">
            <li>核对包装上的型号、材料编号及标签载体。</li>
            <li>核对证明文件的编号、覆盖型号和有效期。</li>
            <li>遇到材料冲突或关键信息不可读，按原文判断是否待澄清。</li>
          </ul>
          <details><summary>完整规则原文</summary>{text.map((s, i) => <p key={i}>{s}</p>)}</details>
        </> : text.map((s, i) => <p key={i}>{s}</p>)}
      </section>
      <section>
        <details>
          <summary>规则定义与执行版本</summary>
          {imported && <p>导入来源　{imported}</p>}
          <pre>{JSON.stringify({ record: r, executor }, null, 2)}</pre>
        </details>
        <details>
          <summary>构建当前规则</summary>
          <SingleBuild key={r.rule_id + r.version} selected={r} />
        </details>
        <details open={batchId ? true : undefined}>
          <summary>批量构建与检查</summary>
          <RuleBatches batchId={batchId} />
        </details>
      </section>
    </article>
  );
}
export default function RuleLibrary({ batchId }) {
  const [records, setRecords] = useState([]),
    [error, setError] = useState(''),
    [q, search] = useState(''),
    [key, select] = useState('B001@3.1');
  const [batch, setBatch] = useState(null),
    [source, choose] = useState('built'),
    [panel, setPanel] = useState(batchId ? 'batches' : 'catalog');
  useEffect(() => {
    let active = true;
    request('/workbench/rules')
      .then((rows) => active && setRecords(rows))
      .catch((e) => active && setError(e.message));
    try {
      setBatch(unpackRules(currentSetting('rules')));
    } catch (e) {
      setError(e.message);
    }
    return () => {
      active = false;
    };
  }, []);
  const rows =
    source === 'imported' && batch
      ? batch.rules.map((x) => {
          const built = records.find(
            (a) =>
              a.record.rule_id === x.id &&
              a.record.version === x.version &&
              a.record.rule_text === x.text &&
              a.record.title === x.title,
          );
          return {
            ...built,
            record: built?.record || {
              rule_id: x.id,
              version: x.version,
              title: x.title,
              rule_text: x.text,
            },
            imported: batch.name,
          };
        })
      : records;
  const visible = rows.filter(({ record: r }) =>
    [r.rule_id, r.title, r.rule_family]
      .join(' ')
      .toLowerCase()
      .includes(q.trim().toLowerCase()),
  );
  const id = (r) => r.rule_id + '@' + r.version;
  const selected = visible.find((x) => id(x.record) === key) || visible[0];
  return (
    <>
      <nav className="tabs" aria-label="规则库功能">
        {[
          ['catalog', '规则目录'],
          ['import', '导入规则包'],
          ['build', '单条规则构建'],
          ['batches', '批量构建（60条）'],
        ].map(([k, label]) => (
          <a
            key={k}
            href={'#/rules' + (k === 'catalog' ? '' : '/' + k)}
            aria-current={panel === k ? 'page' : undefined}
            onClick={(e) => {
              e.preventDefault();
              setPanel(k);
            }}
          >
            {label}
          </a>
        ))}
      </nav>
      {panel === 'import' && (
        <section className="sheet pad">
          <RuleImport
            onImported={(b) => {
              setBatch(b);
              choose('imported');
              search('');
              select('');
            }}
          />
        </section>
      )}
      {panel === 'build' && (
        <section className="sheet pad">
          <SingleBuild key={selected ? selected.record.rule_id + selected.record.version : 'default'} selected={selected?.record} />
        </section>
      )}
      {panel === 'batches' && (
        <section className="sheet pad">
          <RuleBatches batchId={batchId} />
        </section>
      )}
      {panel === 'catalog' && (
      <>
      <div className="toolbar">
        <label className="search">
          <Icon name="search" />
          <input
            aria-label="搜索规则"
            placeholder="搜索规则名称、编号或类别"
            value={q}
            onChange={(e) => search(e.target.value)}
          />
        </label>
        <select
          aria-label="规则来源"
          value={source}
          onChange={(e) => choose(e.target.value)}
        >
          <option value="built">已构建规则</option>
          {batch && <option value="imported">导入的规则 · {batch.name}</option>}
        </select>
      </div>
      {error && <p role="alert">{error}</p>}
      <div className="library-layout">
        <aside className="sheet">
          <header className="sheet-head">
            <h2>规则目录</h2>
            <small className="push">{visible.length} 个版本</small>
          </header>
          <div className="item-list">
            {visible.map((x) => (
              <button
                key={id(x.record)}
                aria-pressed={selected === x}
                onClick={() => select(id(x.record))}
              >
                <strong>{x.record.title}</strong>
                <small>
                  {x.record.rule_id}　版本 {x.record.version}
                </small>
              </button>
            ))}
          </div>
        </aside>
        {selected ? (
          <Detail item={selected} batchId={batchId} />
        ) : (
          <div className="sheet pad">
            {records.length ? '没有匹配的规则。' : '正在读取已构建规则…'}
          </div>
        )}
      </div>
      </>
      )}
    </>
  );
}
