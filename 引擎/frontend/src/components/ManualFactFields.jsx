import React from 'react';
import { blankSource, numericInput, options, sourceFields, validDate } from '../manualAuditForm.js';

const names = { value: '已观察到原文', absent: '未出现', unreadable: '无法读清', unknown: '未知', ok: '可访问', error: '访问失败', package: '包装', tag: '附签', certificate: '证明', other: '其他', photo: '实拍', design: '设计稿', render: '渲染图', complete: '完整', incomplete: '不完整', yes: '已作废', no: '未作废', outer_package: '外包装标签', fixed_tag: '固定附签', attached: '连接', detached: '脱离' };
export const fieldId = path => 'manual-' + encodeURIComponent(path);
export function Field({ path, label, value, onChange, choices, errors = {}, optional = false, type = 'text', help }) {
  const id = fieldId(path), error = errors[path];
  const props = { id, name: path, value: value ?? '', onChange: e => onChange(type === 'number' ? numericInput(e.target.value) : e.target.value), 'aria-invalid': !!error, 'aria-describedby': id + '-help', 'aria-required': !optional };
  return <div className="mf-field"><label htmlFor={id}>{label}{optional ? '（选填）' : ' *'}</label>
    {choices ? <select {...props}><option value="">请选择，不使用默认事实</option>{choices.map(c => {
      const [v, text] = Array.isArray(c) ? c : [c, names[c] ? `${names[c]} · ${c}` : c];
      return <option key={v} value={v}>{text}</option>;
    })}</select> : <input {...props} type={type} step={type === 'number' ? 'any' : undefined}/>}
    <small id={id + '-help'}>{help}{error && <span className="mf-error" role="alert">{error}</span>}</small>
  </div>;
}
export function Issue({ path, errors }) { return errors[path] ? <p id={fieldId(path)} tabIndex={-1} className="mf-error" role="alert">{errors[path]}</p> : null; }
export function BoolField(props) {
  const { value, onChange, nullable = false } = props;
  return <Field {...props} value={value === true ? 'true' : value === false ? 'false' : value === null ? 'null' : ''}
    choices={[[ 'true', '是 · true' ], ['false', '否 · false'], ...(nullable ? [['null', '未知 · null']] : [])]}
    onChange={v => onChange(v === 'true' ? true : v === 'false' ? false : v === 'null' ? null : '')}/>;
}
export function TextObservation({ value, onChange, path, label, errors, date = false }) {
  return <fieldset className="mf-subgroup"><legend>{label}</legend>
    <Field path={path + '.status'} label="观察状态" choices={options.status} value={value.status} errors={errors}
      onChange={status => onChange({ status, value: status === 'value' ? (value.value ?? '') : null })}/>
    {value.status === 'value' && <Field path={path + '.value'} label="可见原文" value={value.value} errors={errors} onChange={text => onChange({ ...value, value: text })}
      help="保留原始字符；不修正编号、相似字符或证明日期。"/>}
    <Issue path={path} errors={errors}/>
    {date && value.status === 'value' && !validDate(value.value) && <p className="mf-warning">日期格式或公历值异常；如果这是材料原文，请保留。此提示不阻止提交。</p>}
  </fieldset>;
}
export function SourceEditor({ value, onChange, path, materials, errors }) {
  const selected = materials.findIndex(m => m.material_id === value.material_id && m.page_index === value.page_index);
  return <fieldset className="mf-source"><legend>来源页面与人工坐标</legend>
    <Field path={path + '.material_id'} label="已登记页面" value={selected < 0 ? '' : String(selected)} errors={errors}
      choices={materials.map((m, i) => [String(i), `${m.material_id || '未填ID'} / 第${m.page_index || '?'}页`])}
      help="切换页面会清空旧坐标；未选择来源不会被自动补齐。"
      onChange={v => {
        if (v === '') { onChange(blankSource()); return; }
        // Select values are indices, not page numbers. Reject stale/invalid selections.
        const index = Number(v);
        if (!Number.isSafeInteger(index) || String(index) !== v || index < 0 || index >= materials.length) return;
        const m = materials[index];
        if (m.material_id === value.material_id && m.page_index === value.page_index) return;
        onChange({ material_id: m.material_id, page_index: m.page_index, bbox: null });
      }}/>
    <Issue path={path} errors={errors}/><Issue path={path + '.page_index'} errors={errors}/>
    <details open={!!errors[path + '.bbox'] || undefined}><summary>高级：bbox（选填，归一化xyxy）</summary>
      <label><input type="checkbox" checked={value.bbox != null} onChange={e => onChange({ ...value, bbox: e.target.checked ? ['', '', '', ''] : null })}/>我有人工提供的可靠坐标</label>
      {value.bbox != null && <div className="mf-grid">{['x1', 'y1', 'x2', 'y2'].map((axis, i) => <Field key={axis} path={path + '.bbox.' + i} label={axis} type="number" value={value.bbox[i]} errors={errors}
        onChange={v => onChange({ ...value, bbox: value.bbox.map((x, j) => j === i ? v : x) })}/>)}</div>}
      <Issue path={path + '.bbox'} errors={errors}/><p className="muted">没有坐标只保留页面引用，不表示已经框选或识别。</p>
    </details>
  </fieldset>;
}
export function SourceList({ value, onChange, path, materials, errors }) {
  return <div className="mf-sources"><Issue path={path} errors={errors}/>{value.map((s, i) => <div key={i}>
    <SourceEditor value={s} onChange={v => onChange(value.map((x, j) => j === i ? v : x))} path={`${path}[${i}]`} materials={materials} errors={errors}/>
    <button type="button" onClick={() => onChange(value.filter((_, j) => j !== i))}>删除来源 {i + 1} · {path}</button>
  </div>)}<button type="button" disabled={value.length >= 64} onClick={() => onChange([...value, blankSource()])}>添加来源 · {path}</button></div>;
}
export function RecordFields({ record, kind, index, onChange, materials, errors }) {
  const path = `facts.${kind}[${index}]`, set = (k, v) => onChange({ ...record, [k]: v });
  const listProps = { materials, errors };
  return <>
    <Field path={path + '.record_id'} label="记录ID" value={record.record_id} errors={errors} onChange={v => set('record_id', v)}/>
    <SourceList {...listProps} path={path + '.sources'} value={record.sources} onChange={v => set('sources', v)}/>
    <BoolField path={path + '.scope_complete'} label="检查范围是否完整" value={record.scope_complete} errors={errors} onChange={v => set('scope_complete', v)}/>
    <Field path={path + '.voided'} label="作废状态" choices={options.voided} value={record.voided} errors={errors} onChange={v => set('voided', v)}/>
    <TextObservation path={path + '.material_number'} label="材料编号" value={record.material_number} errors={errors} onChange={v => set('material_number', v)}/>
    {kind === 'labels' ? <>
      <TextObservation path={path + '.model'} label="标签型号" value={record.model} errors={errors} onChange={v => set('model', v)}/>
      <Field path={path + '.carrier'} label="标签载体" choices={options.carrier} value={record.carrier} errors={errors} onChange={v => set('carrier', v)}/>
      <BoolField path={path + '.printed_or_pasted'} label="是否印刷或粘贴" nullable value={record.printed_or_pasted} errors={errors} onChange={v => set('printed_or_pasted', v)}/>
      <Field path={path + '.attachment'} label="附签连接状态" choices={options.attachment} value={record.attachment} errors={errors} onChange={v => set('attachment', v)}/>
      <BoolField path={path + '.connection_visible'} label="连接关系是否可见" nullable value={record.connection_visible} errors={errors} onChange={v => set('connection_visible', v)}/>
      <label><input type="checkbox" checked={record.connection_source != null} onChange={e => set('connection_source', e.target.checked ? blankSource() : null)}/>填写独立连接来源（选填）</label>
      {record.connection_source != null && <SourceEditor {...listProps} path={path + '.connection_source'} value={record.connection_source} onChange={v => set('connection_source', v)}/>}
    </> : <>
      <Field path={path + '.covered_models_status'} label="覆盖型号状态" choices={options.status} value={record.covered_models_status} errors={errors}
        onChange={v => onChange({ ...record, covered_models_status: v, covered_models: v === 'value' ? (record.covered_models ?? ['']) : null })}/>
      {record.covered_models_status === 'value' && <fieldset className="mf-subgroup"><legend>覆盖型号（逐项原文）</legend>
        {record.covered_models.map((v, i) => <div key={i}><Field path={`${path}.covered_models[${i}]`} label={`型号 ${i + 1}`} value={v} errors={errors}
          onChange={text => set('covered_models', record.covered_models.map((x, j) => i === j ? text : x))}/>
          <button type="button" onClick={() => set('covered_models', record.covered_models.filter((_, j) => i !== j))}>删除覆盖型号 {i + 1}</button></div>)}
        <button type="button" onClick={() => set('covered_models', [...record.covered_models, ''])}>添加覆盖型号</button>
      </fieldset>}
      <Issue path={path + '.covered_models'} errors={errors}/>
      {['start_date', 'end_date'].map(k => <TextObservation key={k} date path={path + '.' + k} label={k === 'start_date' ? '证明起始日期原文' : '证明截止日期原文'} value={record[k]} errors={errors} onChange={v => set(k, v)}/>)}
    </>}
    <details open={Object.keys(errors).some(p => p.startsWith(path + '.field_sources')) || undefined}><summary>高级：字段级来源（选填）</summary>
      <Issue path={path + '.field_sources'} errors={errors}/>
      {Object.entries(record.field_sources).map(([k, refs]) => <fieldset key={k} className="mf-subgroup"><legend>{k}</legend>
        <SourceList {...listProps} path={path + '.field_sources.' + k} value={refs} onChange={v => set('field_sources', { ...record.field_sources, [k]: v })}/>
        <button type="button" onClick={() => set('field_sources', Object.fromEntries(Object.entries(record.field_sources).filter(([key]) => key !== k)))}>删除字段来源 {k}</button>
      </fieldset>)}
      <Field path={path + '.field_sources.add'} label="添加字段来源组" optional value="" errors={{}}
        choices={sourceFields(kind).filter(k => !Object.hasOwn(record.field_sources, k))}
        onChange={k => { if (k) set('field_sources', { ...record.field_sources, [k]: [] }); }}/>
      <p className="muted">来源须属于本记录页面；填写字段关联不代表系统验证了图片内容。</p>
    </details>
  </>;
}
