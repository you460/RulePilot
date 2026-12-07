import { routeFor } from './navigation.js';

export const options = {
  status: ['value', 'absent', 'unreadable', 'unknown'],
  access: ['ok', 'error'], content_kind: ['package', 'tag', 'certificate', 'other', 'unknown'],
  source_type: ['photo', 'design', 'render', 'unknown'], inspection: ['complete', 'incomplete', 'unknown'],
  voided: ['yes', 'no', 'unknown'], carrier: ['outer_package', 'fixed_tag', 'other', 'unknown'],
  attachment: ['attached', 'detached', 'unknown'], media_type: ['image/png', 'image/jpeg', 'application/pdf'],
};
export const metadataFields = ['market', 'category', 'power_mode', 'declared_model', 'package_longest_edge_mm'];
export const recordFields = ['record_id', 'sources', 'field_sources', 'scope_complete', 'voided'];
export const labelFields = ['model', 'material_number', 'carrier', 'printed_or_pasted', 'attachment', 'connection_visible', 'connection_source'];
export const certificateFields = ['material_number', 'covered_models_status', 'covered_models', 'start_date', 'end_date'];
export const sourceFields = kind => ['scope_complete', 'voided', ...(kind === 'labels' ? labelFields : certificateFields)];
export const codePoints = text => [...text].length;
// Python str.strip whitespace, rather than JavaScript trim's different Unicode set.
const space = '[\\u0009-\\u000d\\u001c-\\u0020\\u0085\\u00a0\\u1680\\u2000-\\u200a\\u2028\\u2029\\u202f\\u205f\\u3000]';
const strip = text => text.replace(new RegExp(`^${space}+|${space}+$`, 'g'), '');
const object = x => x !== null && typeof x === 'object' && !Array.isArray(x);
const own = (x, key) => Object.hasOwn(x, key);
const finite = x => typeof x === 'number' && Number.isFinite(x);
export function numericInput(raw) {
  return raw !== '' && /^[+-]?(?:\d+\.?\d*|\.\d+)(?:e[+-]?\d+)?$/i.test(raw) && Number.isFinite(Number(raw)) ? Number(raw) : raw;
}
export function validDate(raw) {
  if (typeof raw !== 'string') return false;
  // Validate the exact submitted value: no normalization, trimming or trailing LF.
  if (raw.length !== 10 || !/^[0-9]{4}-[0-9]{2}-[0-9]{2}$/.test(raw)) return false;
  const [y, m, d] = raw.split('-').map(Number);
  const days = [31, y % 4 === 0 && (y % 100 !== 0 || y % 400 === 0) ? 29 : 28, 31, 30, 31, 30, 31, 31, 30, 31, 30, 31];
  return y >= 1 && m >= 1 && m <= 12 && d >= 1 && d <= days[m - 1];
}
export function safeRelative(x) {
  return typeof x === 'string' && !!strip(x) && codePoints(x) <= 4096 &&
    // A1 uses Python re.search for the unanchored-ending Schema .+: only leading LF
    // fails here. CR/U+2028/U+2029 and embedded/trailing LF are not blanket-banned.
    // contracts.safe_relative adds the segment/colon/backslash/NUL/length checks below.
    x[0] !== '\n' &&
    !/[\\\x00:]/.test(x) && x.split('/').every(p => !['', '.', '..'].includes(p));
}
export const blankSource = () => ({ material_id: '', page_index: '', bbox: null });
export const blankText = () => ({ status: '', value: null });
export function blankRecord(kind) {
  const common = { record_id: '', sources: [], field_sources: {}, scope_complete: '', voided: '', material_number: blankText() };
  return kind === 'labels' ? { ...common, model: blankText(), carrier: '', printed_or_pasted: '', attachment: '', connection_visible: '', connection_source: null }
    : { ...common, covered_models_status: '', covered_models: null, start_date: blankText(), end_date: blankText() };
}
export const emptyDraft = () => ({ input_mode: 'manual', task: { audit_unit_id: '', sample_id: '', rule_id: 'B001', rule_version: '', review_date: '', metadata: {}, materials: [] }, facts: { materials: [], labels: [], certificates: [] } });
export function addMaterial(draft) {
  return { ...draft, task: { ...draft.task, materials: [...draft.task.materials, { material_id: '', role: '', relative_path: '', media_type: '', page_index: '' }] },
    facts: { ...draft.facts, materials: [...draft.facts.materials, { source: blankSource(), access: '', content_kind: '', source_type: '', inspection: '' }] } };
}
export const addRecord = (draft, kind) => ({ ...draft, facts: { ...draft.facts, [kind]: [...draft.facts[kind], blankRecord(kind)] } });
export const removeRecord = (draft, kind, index) => ({ ...draft, facts: { ...draft.facts, [kind]: draft.facts[kind].filter((_, i) => i !== index) } });

export function validatePayload(data) {
  const errors = {};
  const fail = (p, message) => { errors[p] ??= message; };
  function shape(x, p, required, optional = []) {
    if (!object(x)) { fail(p || 'payload', '必须为对象。'); return false; }
    const fieldPath = k => p ? `${p}.${k}` : k;
    for (const k of required) if (!own(x, k)) fail(fieldPath(k), '缺少必填字段。');
    for (const k of Object.keys(x)) if (![...required, ...optional].includes(k)) fail(fieldPath(k), '不允许额外字段。');
    return true;
  }
  function string(x, p, max, nonblank = true) {
    if (typeof x !== 'string' || !(nonblank ? strip(x) : x) || codePoints(x) > max) fail(p, `必须为${nonblank ? '非空白' : '非空'}字符串，最多${max}个Unicode码点。`);
  }
  const choice = (x, p, values) => { if (!values.includes(x)) fail(p, '请选择契约允许的值。'); };
  function list(x, p, min, max) {
    if (!Array.isArray(x)) { fail(p, '必须为数组。'); return []; }
    if (x.length < min || x.length > max) fail(p, `项数须为${min}～${max}。`);
    return x;
  }
  // JS precision guard in addition to the backend's strict integer >= 1 contract.
  function page(x, p) { if (typeof x !== 'number' || !Number.isSafeInteger(x) || x < 1) fail(p, '请输入可精确表示的正整数，不截断小数。'); }
  const pageKey = s => JSON.stringify([s?.material_id, s?.page_index]);
  let references = 0;
  const pages = new Set();
  function source(s, p, recordPages) {
    references++;
    if (!shape(s, p, ['material_id', 'page_index'], ['bbox'])) return;
    string(s.material_id, `${p}.material_id`, 128, false); page(s.page_index, `${p}.page_index`);
    if (!pages.has(pageKey(s))) fail(p, '来源必须属于已登记材料及对应页面。');
    if (recordPages && !recordPages.has(pageKey(s))) fail(p, '字段或连接来源必须属于本记录的来源页面。');
    if (own(s, 'bbox') && s.bbox !== null) {
      const b = s.bbox;
      if (!Array.isArray(b) || b.length !== 4 || !b.every(finite) || !(0 <= b[0] && b[0] < b[2] && b[2] <= 1 && 0 <= b[1] && b[1] < b[3] && b[3] <= 1)) fail(`${p}.bbox`, '坐标须为4个有限数字，0≤x1<x2≤1，0≤y1<y2≤1。');
    }
  }
  function text(x, p) {
    if (!shape(x, p, ['status', 'value'])) return;
    choice(x.status, `${p}.status`, options.status);
    if (x.status === 'value') { if (typeof x.value !== 'string' || !strip(x.value)) fail(`${p}.value`, '请输入直接观察到的非空文本。'); }
    else if (x.value !== null) fail(`${p}.value`, '缺失、不可读或未知时必须为null，不得补猜。');
  }
  // F3 requires explicit manual mode even though CreateAudit supplies a backend default.
  if (!shape(data, '', ['task', 'facts', 'input_mode'])) return { errors, references };
  choice(data.input_mode, 'input_mode', ['manual']);
  const t = data.task, f = data.facts;
  if (shape(t, 'task', ['audit_unit_id', 'sample_id', 'rule_id', 'rule_version', 'review_date', 'metadata', 'materials'])) {
    for (const k of ['audit_unit_id', 'sample_id', 'rule_id', 'rule_version', 'review_date']) string(t[k], `task.${k}`, 256);
    choice(t.rule_id, 'task.rule_id', ['B001']); choice(t.rule_version, 'task.rule_version', ['3.0', '3.1']);
    if (!validDate(t.review_date)) fail('task.review_date', '审核日期必须为真实公历YYYY-MM-DD，不使用系统日期代替。');
    // B001 Metadata: extra='ignore'; the official metadata object is open-ended.
    // Do not invent enums or strip unknown metadata from the submitted object.
    if (!object(t.metadata)) fail('task.metadata', '必须为对象。');
    else {
      for (const k of metadataFields) if (own(t.metadata, k) && t.metadata[k] !== null) {
        const v = t.metadata[k];
        if (k === 'package_longest_edge_mm' ? !finite(v) || v <= 0 : typeof v !== 'string') fail(`task.metadata.${k}`, k === 'package_longest_edge_mm' ? '有值时必须为有限正数。' : '必须为字符串、null或缺省。');
      }
      if (own(t.metadata, 'material_context') && !object(t.metadata.material_context)) fail('task.metadata.material_context', '必须为对象，不能为null。');
    }
    const mids = new Set();
    // RulePilot application guard: official task Schema has no maxItems here.
    // With _bind's one-observation-per-page rule, B001Facts can cover at most 100.
    for (const [i, m] of list(t.materials, 'task.materials', 0, 100).entries()) {
      const p = `task.materials[${i}]`;
      if (!shape(m, p, ['material_id', 'role', 'relative_path', 'media_type', 'page_index'])) continue;
      string(m.material_id, `${p}.material_id`, 128); string(m.role, `${p}.role`, 128);
      if (mids.has(m.material_id)) fail(`${p}.material_id`, '同一任务的材料ID必须唯一，不能按页面合并。');
      mids.add(m.material_id); pages.add(pageKey(m));
      if (!safeRelative(m.relative_path)) fail(`${p}.relative_path`, '相对路径须≤4096码点；禁止反斜杠、NUL、冒号、绝对路径、空段、.和..。');
      choice(m.media_type, `${p}.media_type`, options.media_type); page(m.page_index, `${p}.page_index`);
    }
  }
  if (shape(f, 'facts', ['materials', 'labels', 'certificates'])) {
    const observed = new Set();
    // Separate B001Facts.materials model limit; not the task array's Schema rule.
    for (const [i, m] of list(f.materials, 'facts.materials', 0, 100).entries()) {
      const p = `facts.materials[${i}]`;
      if (!shape(m, p, ['source', 'access', 'content_kind', 'source_type', 'inspection'])) continue;
      source(m.source, `${p}.source`);
      if (observed.has(pageKey(m.source))) fail(`${p}.source`, '同一任务页面只能有一项材料观察。');
      observed.add(pageKey(m.source));
      for (const k of ['access', 'content_kind', 'source_type', 'inspection']) choice(m[k], `${p}.${k}`, options[k]);
      const context = t?.metadata?.material_context;
      if (object(context) && own(context, m.source?.material_id)) {
        const c = context[m.source.material_id];
        if (!object(c)) fail('task.metadata.material_context', '材料上下文项必须为对象。');
        else if (own(c, 'source_type') && c.source_type !== m.source_type) fail(`${p}.source_type`, '必须与任务material_context声明一致。');
      }
    }
    if (observed.size !== pages.size || [...pages].some(p => !observed.has(p))) fail('facts.materials', '材料观察必须与任务材料页面一一对应。');
    const ids = new Set();
    for (const kind of ['labels', 'certificates']) for (const [i, r] of list(f[kind], `facts.${kind}`, 0, 100).entries()) {
      const p = `facts.${kind}[${i}]`, fields = kind === 'labels' ? labelFields : certificateFields;
      if (!shape(r, p, [...recordFields.filter(k => k !== 'field_sources'), ...fields.filter(k => k !== 'connection_source')], ['field_sources', ...(kind === 'labels' ? ['connection_source'] : [])])) continue;
      string(r.record_id, `${p}.record_id`, 128, false);
      if (ids.has(r.record_id)) fail(`${p}.record_id`, '标签和证明的记录ID必须合并唯一，重复材料须使用不同记录ID。');
      ids.add(r.record_id);
      const rs = list(r.sources, `${p}.sources`, 1, 64), recordPages = new Set(rs.map(pageKey));
      rs.forEach((s, j) => source(s, `${p}.sources[${j}]`));
      if (typeof r.scope_complete !== 'boolean') fail(`${p}.scope_complete`, '必须明确选择是或否。');
      choice(r.voided, `${p}.voided`, options.voided);
      if (own(r, 'field_sources')) {
        if (!object(r.field_sources)) fail(`${p}.field_sources`, '必须为对象。');
        else {
          if (Object.keys(r.field_sources).length > 16) fail(`${p}.field_sources`, '字段来源最多16组。');
          for (const [key, refs] of Object.entries(r.field_sources)) {
            const fp = `${p}.field_sources.${key}`;
            if (!sourceFields(kind).includes(key)) fail(fp, '不允许的字段来源键。');
            list(refs, fp, 1, 64).forEach((s, j) => source(s, `${fp}[${j}]`, recordPages));
          }
        }
      }
      text(r.material_number, `${p}.material_number`);
      if (kind === 'labels') {
        text(r.model, `${p}.model`);
        for (const k of ['carrier', 'attachment']) choice(r[k], `${p}.${k}`, options[k]);
        for (const k of ['printed_or_pasted', 'connection_visible']) if (r[k] !== null && typeof r[k] !== 'boolean') fail(`${p}.${k}`, '请选择是、否或未知。');
        if (own(r, 'connection_source') && r.connection_source !== null) source(r.connection_source, `${p}.connection_source`, recordPages);
      } else {
        choice(r.covered_models_status, `${p}.covered_models_status`, options.status);
        if (r.covered_models_status === 'value') {
          if (!Array.isArray(r.covered_models) || !r.covered_models.length) fail(`${p}.covered_models`, '请逐项填写完整可见型号，至少一项，不补猜。');
          else r.covered_models.forEach((x, j) => {
            if (typeof x !== 'string' || !strip(x)) {
              fail(`${p}.covered_models[${j}]`, '请填写此项直接观察到的非空型号原文。');
              fail(`${p}.covered_models`, '请逐项填写完整可见型号，至少一项，不补猜。');
            }
          });
        } else if (r.covered_models !== null) fail(`${p}.covered_models`, '非value状态必须为null。');
        text(r.start_date, `${p}.start_date`); text(r.end_date, `${p}.end_date`);
      }
    }
  }
  if (references > 800) fail('facts', '来源引用总数不得超过800；按出现次数计数，不去重。');
  return { errors, references };
}

export function submissionMessage(error) {
  const messages = { 409: '请求键内容冲突，请保留原提交核查，不自动换键。', 413: '请求过大，请减少输入后明确开始新提交。', 422: '后端拒绝输入，请核对字段；后端没有提供具体字段位置。', 500: '服务内部错误。', 503: '服务或存储暂不可用。' };
  const prefix = error.kind === 'timeout' ? '等待超时。' : error.kind === 'aborted' ? '已停止等待，不代表后端取消或回滚。' : error.kind === 'network' ? '未取得网络响应。' : messages[error.status] || '未取得有效创建响应。';
  return prefix + (error.outcomeUnknown ? '结果未知，任务可能已创建。不要直接新建任务，请重试原提交。' : '') + (error.code ? ` 错误代码：${error.code}` : '');
}

// F3 orchestration only. Keys and frozen request bodies remain owned by the F2 handle.
export function createSubmission({ api, navigate, onChange = () => {} }) {
  let state = { status: 'editing', errors: {}, message: '' }, handle, pending = false, disposed = false, controller;
  const publish = next => { state = next; if (!disposed) onChange(state); };
  async function send() {
    if (pending || disposed || state.status === 'success') return;
    pending = true; controller = new AbortController();
    publish({ status: 'submitting', errors: {}, message: '正在创建任务，请勿重复提交。' });
    try {
      const result = await handle.submit({ signal: controller.signal });
      if (disposed) return;
      let target;
      try { target = routeFor('audit', result.audit_id); }
      catch { throw { kind: 'invalid_response', outcomeUnknown: true }; }
      publish({ status: 'success', errors: {}, target, message: '任务已创建；尚未执行审核。' });
      try { navigate(target); }
      catch { publish({ status: 'success', errors: {}, target, message: '任务已创建，跳转未完成。请使用详情链接，不要重新提交。' }); }
    } catch (error) {
      if (!disposed) publish({ status: error.outcomeUnknown ? 'unknown' : 'rejected', errors: {}, message: submissionMessage(error) });
    } finally { pending = false; }
  }
  return {
    getState: () => state,
    start(payload) {
      if (pending || disposed || !['editing', 'invalid'].includes(state.status)) return;
      const { errors } = validatePayload(payload);
      if (Object.keys(errors).length) { publish({ status: 'invalid', errors, message: '请修正以下字段。' }); return; }
      try { handle = api.prepareAudit(payload); }
      catch { publish({ status: 'rejected', errors: {}, message: '请求无法序列化；未发出请求。' }); return; }
      return send();
    },
    retry() { if (state.status === 'unknown') return send(); },
    beginNew() {
      if (pending || disposed || state.status !== 'rejected') return false;
      handle = undefined; publish({ status: 'editing', errors: {}, message: '已开始新的逻辑提交，请修改并重新检查。' }); return true;
    },
    dispose() { disposed = true; controller?.abort(); },
  };
}
