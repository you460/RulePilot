import React, { useEffect, useRef, useState } from 'react';
import { createApi } from '../api.js';
import { addMaterial, addRecord, removeRecord, createSubmission, emptyDraft, metadataFields, options, validatePayload } from '../manualAuditForm.js';
import { Field, Issue, RecordFields, SourceEditor, fieldId } from './ManualFactFields.jsx';

const client = createApi();
const navigate = target => { window.location.hash = target; };
const metadataNames = { market: '市场', category: '商品类别', power_mode: '供电方式', declared_model: '申报型号', package_longest_edge_mm: '包装最长边（mm）' };

export function ManualAuditFormView({ draft, change, state, submit, retry, beginNew, focusError }) {
  const errors = state.errors, t = draft.task, f = draft.facts;
  const locked = ['submitting', 'unknown', 'rejected', 'success'].includes(state.status);
  const setTask = (key, value) => change({ ...draft, task: { ...t, [key]: value } });
  const setMeta = (key, value, omit = false) => {
    const metadata = { ...t.metadata };
    if (omit) delete metadata[key]; else metadata[key] = value;
    setTask('metadata', metadata);
  };
  function updateMaterial(index, key, value) {
    const materials = t.materials.map((m, i) => i === index ? { ...m, [key]: value } : m);
    const observations = f.materials.map((m, i) => i === index && ['material_id', 'page_index'].includes(key) ? { ...m, source: { ...m.source, [key]: value } } : m);
    change({ ...draft, task: { ...t, materials }, facts: { ...f, materials: observations } });
  }
  function observation(index, key, value) {
    change({ ...draft, facts: { ...f, materials: f.materials.map((m, i) => i === index ? { ...m, [key]: value } : m) } });
  }
  const references = validatePayload(draft).references;
  return <form className="manual-form" onSubmit={e => { e.preventDefault(); submit(); }} noValidate>
    <link rel="stylesheet" href={new URL('../manualAuditForm.css', import.meta.url).href}/>
    <p>尚未创建服务端任务。以下信息由人工提供，系统不识别图片、不推断事实。* 为必须明确填写的字段。</p>
    <p className="muted">草稿和提交句柄仅保存在本页内存；离开或刷新会丢失。结果未知时请先重试原提交。</p>
    <fieldset className="mf-editable" disabled={locked}><legend className="mf-sr">人工事实表单</legend>
      <details className="panel" open><summary>1. 任务信息</summary><div className="mf-grid">
        {['audit_unit_id', 'sample_id'].map(k => <Field key={k} path={'task.' + k} label={k === 'audit_unit_id' ? '审核单元ID' : '样本ID'} value={t[k]} errors={errors} onChange={v => setTask(k, v)}/>)}
        <p>规则：B001；输入模式：manual</p>
        <Field path="task.rule_version" label="规则版本" value={t.rule_version} errors={errors} choices={['3.0', '3.1']} onChange={v => setTask('rule_version', v)}/>
        <Field path="task.review_date" label="审核日期" type="date" value={t.review_date} errors={errors} onChange={v => setTask('review_date', v)}/>
      </div><h3>申报信息（可缺省或明确未知，不推断适用性）</h3>
        {metadataFields.map(k => <fieldset key={k} className="mf-subgroup"><legend>{metadataNames[k]}</legend>
          <Field path={'task.metadata.' + k + '.mode'} label="填写方式" optional value={!Object.hasOwn(t.metadata, k) ? 'omit' : t.metadata[k] === null ? 'null' : 'value'} errors={{}}
            choices={[[ 'omit', '不提供此字段（缺省）' ], ['null', '明确未知（null）'], ['value', '填写明确值']]}
            onChange={mode => { if (mode) setMeta(k, mode === 'null' ? null : '', mode === 'omit'); }}/>
          {Object.hasOwn(t.metadata, k) && t.metadata[k] !== null && <Field path={'task.metadata.' + k} label={metadataNames[k]} optional type={k === 'package_longest_edge_mm' ? 'number' : 'text'} value={t.metadata[k]} errors={errors} onChange={v => setMeta(k, v)}/>}
        </fieldset>)}
      </details>
      <details className="panel" open><summary>2. 材料登记</summary>
        <p className="muted">登记路径不代表上传或授权读取文件。每条材料对应一项人工观察；修改ID或删除材料后，原记录引用须人工核对。</p>
        <Issue path="task.materials" errors={errors}/><Issue path="facts.materials" errors={errors}/>
        {t.materials.map((m, i) => <fieldset className="mf-record" key={i}><legend>材料 {i + 1}</legend><div className="mf-grid">
          {['material_id', 'role', 'relative_path', 'media_type', 'page_index'].map(k => <Field key={k} path={`task.materials[${i}].${k}`} label={{ material_id: '材料ID', role: '材料角色（自由文本）', relative_path: '相对路径', media_type: '媒体类型', page_index: '页码' }[k]}
            value={m[k]} type={k === 'page_index' ? 'number' : 'text'} choices={k === 'media_type' ? options.media_type : undefined} errors={errors} onChange={v => updateMaterial(i, k, v)}/>)}
        </div><h4>人工材料观察（与材料登记分开保存）</h4>
          {['access', 'content_kind', 'source_type', 'inspection'].map(k => <Field key={k} path={`facts.materials[${i}].${k}`} label={{ access: '访问情况', content_kind: '内容类别', source_type: '来源类型', inspection: '检查完整性' }[k]} value={f.materials[i][k]} choices={options[k]} errors={errors} onChange={v => observation(i, k, v)}/>)}
          <details open={Object.keys(errors).some(p => p.startsWith(`facts.materials[${i}].source`)) || undefined}><summary>高级：材料观察来源及bbox</summary>
            <SourceEditor path={`facts.materials[${i}].source`} value={f.materials[i].source} materials={[m]} errors={errors} onChange={v => observation(i, 'source', v)}/>
          </details>
          <label><input type="checkbox" checked={Object.hasOwn(t.metadata.material_context ?? {}, m.material_id)} disabled={!m.material_id || !options.source_type.includes(f.materials[i].source_type)}
            onChange={e => setMeta('material_context', e.target.checked ? { ...t.metadata.material_context, [m.material_id]: { source_type: f.materials[i].source_type } } : Object.fromEntries(Object.entries(t.metadata.material_context ?? {}).filter(([id]) => id !== m.material_id)))}/>同时声明此材料的source_type（选填，取当前人工选择；后续不自动改写）</label>
          <button type="button" onClick={() => change({ ...draft, task: { ...t, materials: t.materials.filter((_, j) => i !== j) }, facts: { ...f, materials: f.materials.filter((_, j) => i !== j) } })}>删除材料 {i + 1}（不自动删除其他记录的引用）</button>
        </fieldset>)}
        <Issue path="task.metadata.material_context" errors={errors}/>
        <button type="button" disabled={t.materials.length >= 100} onClick={() => change(addMaterial(draft))}>新增材料</button>
      </details>
      {['labels', 'certificates'].map((kind, group) => <details className="panel" open key={kind}><summary>{group + 3}. {kind === 'labels' ? '标签事实' : '证明事实'}</summary>
        <Issue path={'facts.' + kind} errors={errors}/>
        {f[kind].map((r, i) => <fieldset className="mf-record" key={i}><legend>{kind === 'labels' ? '标签' : '证明'}记录 {i + 1}</legend>
          <RecordFields record={r} kind={kind} index={i} materials={t.materials} errors={errors} onChange={v => change({ ...draft, facts: { ...f, [kind]: f[kind].map((x, j) => i === j ? v : x) } })}/>
          <button type="button" onClick={() => change(removeRecord(draft, kind, i))}>删除{kind === 'labels' ? '标签' : '证明'}记录 {i + 1}</button>
        </fieldset>)}
        <button type="button" disabled={f[kind].length >= 100} onClick={() => change(addRecord(draft, kind))}>新增{kind === 'labels' ? '标签' : '证明'}记录</button>
      </details>)}
    </fieldset>
    <section className="panel" aria-labelledby="manual-check-title"><h2 id="manual-check-title">5. 检查与提交</h2>
      <p>材料 {f.materials.length} / 标签 {f.labels.length} / 证明 {f.certificates.length}；来源引用 {references}/800（重复引用重复计数）。</p>
      {['materials', 'labels', 'certificates'].some(k => !f[k].length) && <p className="mf-warning">存在空列表；缺少证据可能影响后续审核，不代表通过。</p>}
      <Issue path="facts" errors={errors}/>
      {!!Object.keys(errors).length && <div role="alert"><p>请修正字段（点击定位）：</p><ul>{Object.entries(errors).map(([p, msg]) => <li key={p}><button type="button" onClick={() => focusError(p)}>{p}：{msg}</button></li>)}</ul></div>}
      <p role="status" aria-live="polite">{state.message}</p>
      {state.status === 'success' && state.target && <a href={state.target}>打开已创建任务详情</a>}
      <button type="submit" disabled={locked}> {state.status === 'submitting' ? '正在提交…' : '创建审核任务'} </button>
      {state.status === 'unknown' && <button type="button" onClick={retry}>使用原句柄重试（同键同内容）</button>}
      {state.status === 'rejected' && <button type="button" onClick={beginNew}>明确开始新提交并修改内容</button>}
      <p className="muted">只创建任务，不执行B001、不创建Run、不加载结果。后端校验为最终权威。</p>
    </section>
  </form>;
}

export default function ManualAuditForm({ apiClient = client, onNavigate = navigate }) {
  const [draft, setDraft] = useState(emptyDraft);
  const [state, setState] = useState({ status: 'editing', errors: {}, message: '' });
  const submission = useRef(null), container = useRef(null);
  useEffect(() => {
    const current = createSubmission({ api: apiClient, navigate: onNavigate, onChange: setState });
    submission.current = current;
    return () => { current.dispose(); submission.current = null; };
  }, [apiClient, onNavigate]);
  function focusError(path) {
    let node = document.getElementById(fieldId(path));
    if (!node) node = [...(container.current?.querySelectorAll('[name]') ?? [])].find(x => x.name.startsWith(path));
    if (node) { for (let p = node.parentElement; p; p = p.parentElement) if (p.tagName === 'DETAILS') p.open = true; node.focus(); }
  }
  return <div ref={container}><ManualAuditFormView draft={draft} change={setDraft} state={state} submit={() => submission.current?.start(draft)}
    retry={() => submission.current?.retry()} beginNew={() => submission.current?.beginNew()} focusError={focusError}/></div>;
}
