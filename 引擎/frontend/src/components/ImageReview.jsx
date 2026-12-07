import React, { useEffect, useMemo, useState } from 'react';
import { parseRows } from '../evidence.js';
import {
  decodePage,
  encodeFile,
  getNested,
  modes,
  request,
  roles,
  setNested,
  sources,
} from '../reviewData.js';
import AuditReport from './AuditReport.jsx';
import Icon from './Icon.jsx';
import Preview from './Preview.jsx';

const FALLBACK_B001 = {
  rule_id: 'B001',
  title: '桌面灯包装与证明核验',
  rule_text: '',
  category: '基础规则',
  versions: ['3.0', '3.1'],
  default_version: '3.1',
  supported: true,
  unsupported_reason: null,
  has_public_example: true,
  fields: [
    { key: 'market', label: '销售市场', type: 'text', required: false, advanced: false, placeholder: '如 Q' },
    { key: 'category', label: '商品类别', type: 'text', required: false, advanced: false, placeholder: '如 桌面灯' },
    { key: 'power_mode', label: '供电方式', type: 'text', required: false, advanced: false, placeholder: '如 可充电' },
    { key: 'declared_model', label: '申报型号', type: 'text', required: false, advanced: false, placeholder: '输入商品型号' },
    { key: 'package_longest_edge_mm', label: '包装最长边', type: 'number', required: false, advanced: false, unit: '毫米', placeholder: '未知可留空' },
  ],
  materials: {
    roles: ['package_photos', 'certificate_pages'],
    default_role: 'package_photos',
    context_fields: ['source_type'],
    max_pages: 8,
    role_labels: { package_photos: '包装图片', certificate_pages: '证明文件' },
  },
  features: { supports_annotation: true, supports_route_mode: false },
};

const FACE_CHOICES = [
  ['', '未指定'],
  ['front', '正面 (front)'],
  ['back', '背面 (back)'],
  ['left', '左侧面 (left)'],
  ['right', '右侧面 (right)'],
  ['top', '顶面 (top)'],
  ['bottom', '底面 (bottom)'],
];

const today = () => new Date().toLocaleDateString('sv-SE');

const options = (values) =>
  Object.entries(values).map(([v, n]) => (
    <option key={v} value={v}>
      {n}
    </option>
  ));

function validateFiles(files, maxPages = 8) {
  if (files.length > maxPages)
    throw Error(
      maxPages === 1
        ? '该规则每次仅需上传 1 张图片。'
        : `最多上传 ${maxPages} 张图片。`,
    );
  if (files.reduce((s, f) => s + f.size, 0) > 11 * 1024 * 1024)
    throw Error('图片总大小上限为 11 MB。');
  if (files.some((f) => !['image/png', 'image/jpeg'].includes(f.type)))
    throw Error('请选择 PNG 或 JPEG 图片。');
}

function splitMetadata(rawMeta, ruleSpec) {
  const knownRoots = new Set();
  const knownScenario = new Set();
  for (const f of ruleSpec?.fields || []) {
    if (f.key.startsWith('scenario.')) knownScenario.add(f.key.slice(9));
    else knownRoots.add(f.key);
  }
  const formMeta = {};
  const extraMeta = {};
  for (const [k, v] of Object.entries(rawMeta || {})) {
    if (k === 'material_context') continue;
    if (k === 'scenario' && v && typeof v === 'object' && !Array.isArray(v)) {
      const knownPart = {};
      const extraPart = {};
      for (const [sk, sv] of Object.entries(v)) {
        if (knownScenario.has(sk)) knownPart[sk] = sv;
        else extraPart[sk] = sv;
      }
      if (Object.keys(knownPart).length) formMeta.scenario = knownPart;
      if (Object.keys(extraPart).length) extraMeta.scenario = extraPart;
    } else if (knownRoots.has(k)) {
      formMeta[k] = v;
    } else {
      extraMeta[k] = v;
    }
  }
  return {
    formMeta,
    extraJson: Object.keys(extraMeta).length ? JSON.stringify(extraMeta, null, 2) : '',
  };
}

function extractLegacyMetadata(submission) {
  if (submission.metadata && typeof submission.metadata === 'object') {
    return submission.metadata;
  }
  const meta = {};
  for (const k of [
    'market',
    'category',
    'power_mode',
    'declared_model',
    'package_longest_edge_mm',
    'declared_height_cm',
  ]) {
    if (submission[k] != null && submission[k] !== '') meta[k] = submission[k];
  }
  return meta;
}

function TaskImport({ catalogById, load, onError }) {
  const [tasks, setTasks] = useState([]),
    [n, select] = useState(0),
    [files, setFiles] = useState([]);

  async function read(file) {
    if (!file) return;
    try {
      const rows = parseRows(await file.text(), 'tasks');
      setTasks(rows);
      select(0);
      onError('');
    } catch (e) {
      setTasks([]);
      onError(e.message);
    }
  }

  function apply() {
    try {
      const t = tasks[n],
        meta = t.metadata || {};
      const spec = catalogById[t.rule_id];
      if (!spec || !spec.supported)
        throw Error(spec?.unsupported_reason || `规则 ${t.rule_id} 暂不支持在线执行。`);
      if (!spec.versions.includes(t.rule_version))
        throw Error(`在线审核不支持规则 ${t.rule_id} 的 ${t.rule_version} 版本。`);
      const pages = t.materials.map((m) => {
        const hits = files.filter(
          (f) =>
            f.webkitRelativePath.split('/').slice(1).join('/') ===
            m.relative_path,
        );
        if (hits.length !== 1)
          throw Error('请选择包含 ' + m.relative_path + ' 的材料根目录。');
        const ctx = { ...(meta.material_context?.[m.material_id] || {}) };
        return {
          file: hits[0],
          material_id: m.material_id,
          page_index: m.page_index,
          role: m.role,
          source: ctx.source_type || 'unknown',
          standard_front: ctx.is_standard_front_view === true,
          face_id: ctx.face_id || '',
          document_id: ctx.document_id || '',
          component_id: ctx.component_id || '',
          context: ctx,
        };
      });
      validateFiles(
        pages.map((p) => p.file),
        Math.max(spec.materials?.max_pages || 8, Math.min(pages.length, 16)),
      );
      load(t.rule_id, t.rule_version, t.review_date, meta, pages);
    } catch (e) {
      onError(e.message);
    }
  }

  return (
    <details className="import-box">
      <summary>从任务文件（JSONL）导入</summary>
      <p className="muted">完整保留嵌套申报字段、材料编号与引用关系，提交时生成新的审核编号。</p>
      <label>
        任务文件（JSONL）
        <input
          type="file"
          accept=".jsonl,.json"
          onChange={(e) => read(e.target.files[0])}
        />
      </label>
      {tasks.length > 0 && (
        <>
          <label>
            待审核任务（共 {tasks.length} 条）
            <select value={n} onChange={(e) => select(Number(e.target.value))}>
              {tasks.map((t, i) => (
                <option value={i} key={i}>
                  {t.rule_id} ({t.rule_version}) · {t.audit_unit_id}
                </option>
              ))}
            </select>
          </label>
          <label>
            任务文件所在的材料根目录
            <input
              type="file"
              webkitdirectory=""
              onChange={(e) => setFiles(Array.from(e.target.files))}
            />
          </label>
          <button type="button" onClick={apply}>
            载入此任务
          </button>
        </>
      )}
    </details>
  );
}

function FieldInput({ field, value, onChange, jsonDraft, onJsonDraft }) {
  const labelText = field.unit ? `${field.label}（${field.unit}）` : field.label;

  if (field.type === 'boolean') {
    const strVal = value === true ? 'true' : value === false ? 'false' : '';
    return (
      <label key={field.key}>
        {labelText}
        <select
          value={strVal}
          onChange={(e) =>
            onChange(
              e.target.value === ''
                ? undefined
                : e.target.value === 'true',
            )
          }
        >
          <option value="">未指定</option>
          <option value="true">是</option>
          <option value="false">否</option>
        </select>
      </label>
    );
  }

  if (field.type === 'select') {
    return (
      <label key={field.key}>
        {labelText}
        <select
          value={value ?? ''}
          required={field.required}
          onChange={(e) => onChange(e.target.value || undefined)}
        >
          {!field.options?.some((o) => o.value === '') && (
            <option value="">未指定</option>
          )}
          {(field.options || []).map((o) => (
            <option key={o.value} value={o.value}>
              {o.label}
            </option>
          ))}
        </select>
      </label>
    );
  }

  if (field.type === 'string_list' && field.options?.length) {
    const selected = Array.isArray(value) ? value : [];
    const toggle = (v) => {
      const next = selected.includes(v)
        ? selected.filter((x) => x !== v)
        : [...selected, v];
      onChange(next.length ? next : undefined);
    };
    return (
      <div className="field-block" key={field.key}>
        <span className="field-label">{labelText}</span>
        <div className="chip-group">
          {field.options.map((o) => (
            <label className="chip-check" key={o.value}>
              <input
                type="checkbox"
                checked={selected.includes(o.value)}
                onChange={() => toggle(o.value)}
              />
              <span>{o.label}</span>
            </label>
          ))}
        </div>
      </div>
    );
  }

  if (field.type === 'string_list') {
    const text = Array.isArray(value) ? value.join(', ') : value ?? '';
    return (
      <label key={field.key}>
        {labelText}
        <input
          value={text}
          placeholder={field.placeholder || '多项用逗号分隔'}
          onChange={(e) => {
            const raw = e.target.value;
            const list = raw
              .split(/[,，\n]+/)
              .map((s) => s.trim())
              .filter(Boolean);
            onChange(list.length ? list : undefined);
          }}
        />
      </label>
    );
  }

  if (field.type === 'json') {
    const display =
      jsonDraft !== undefined
        ? jsonDraft
        : value != null
          ? JSON.stringify(value, null, 2)
          : '';
    return (
      <label className="field-block" key={field.key}>
        {labelText}
        {field.hint && <small className="muted">{field.hint}</small>}
        <textarea
          rows={3}
          className="mono-input"
          value={display}
          placeholder={field.placeholder || '输入 JSON'}
          onChange={(e) => onJsonDraft(field.key, e.target.value)}
        />
      </label>
    );
  }

  if (field.type === 'number' || field.type === 'integer') {
    return (
      <label key={field.key}>
        {labelText}
        <input
          type="number"
          step={field.type === 'integer' ? 1 : 'any'}
          min={0}
          required={field.required}
          placeholder={field.placeholder}
          value={value ?? ''}
          onChange={(e) => {
            const raw = e.target.value;
            if (raw === '') onChange(undefined);
            else onChange(field.type === 'integer' ? parseInt(raw, 10) : Number(raw));
          }}
        />
      </label>
    );
  }

  if (field.type === 'date') {
    return (
      <label key={field.key}>
        {labelText}
        <input
          type="date"
          required={field.required}
          value={value ?? ''}
          onChange={(e) => onChange(e.target.value || undefined)}
        />
      </label>
    );
  }

  return (
    <label key={field.key}>
      {labelText}
      <input
        maxLength={256}
        required={field.required}
        placeholder={field.placeholder}
        value={value ?? ''}
        onChange={(e) => onChange(e.target.value)}
      />
    </label>
  );
}

export default function ImageReview({ restore }) {
  const [catalog, setCatalog] = useState([FALLBACK_B001]);
  const [rule, setRule] = useState('B001');
  const [version, setVersion] = useState('3.1');
  const [reviewDate, setReviewDate] = useState(today);
  const [meta, setMeta] = useState({});
  const [jsonDrafts, setJsonDrafts] = useState({});
  const [extraJson, setExtraJson] = useState('');
  const [pages, setPages] = useState([]);
  const [mode, setMode] = useState('local');
  const [available, setAvailable] = useState({});
  const [annotation, setAnnotation] = useState('');
  const [target, setTarget] = useState(0);
  const [ruleQuery, setRuleQuery] = useState('');
  const [categoryFilter, setCategoryFilter] = useState('');
  const [busy, setBusy] = useState('');
  const [elapsedSec, setElapsedSec] = useState(0);
  const [error, setError] = useState('');
  const [saved, save] = useState(null);
  const [resetKey, setResetKey] = useState(0);

  useEffect(() => {
    if (busy !== '正在审核') {
      setElapsedSec(0);
      return;
    }
    const startedAt = Date.now();
    const id = setInterval(() => {
      setElapsedSec((Date.now() - startedAt) / 1000);
    }, 200);
    return () => clearInterval(id);
  }, [busy]);

  useEffect(() => {
    let active = true;
    request('/image-review/rules')
      .then((items) => {
        if (active && Array.isArray(items) && items.length) setCatalog(items);
      })
      .catch(() => {});
    return () => {
      active = false;
    };
  }, []);

  const catalogById = useMemo(
    () => Object.fromEntries(catalog.map((item) => [item.rule_id, item])),
    [catalog],
  );
  const currentRule = catalogById[rule] || catalog[0] || FALLBACK_B001;
  const categories = useMemo(
    () => [...new Set(catalog.map((item) => item.category).filter(Boolean))],
    [catalog],
  );
  const filteredCatalog = useMemo(() => {
    const q = ruleQuery.trim().toLowerCase();
    return catalog.filter(
      (item) =>
        (!categoryFilter || item.category === categoryFilter) &&
        (!q ||
          item.rule_id.toLowerCase().includes(q) ||
          item.title.toLowerCase().includes(q)),
    );
  }, [catalog, ruleQuery, categoryFilter]);

  const supportsAnnotation = !!currentRule.features?.supports_annotation;
  const supportsRouteMode = !!currentRule.features?.supports_route_mode;
  const primaryFields = (currentRule.fields || []).filter((f) => !f.advanced);
  const advancedFields = (currentRule.fields || []).filter((f) => f.advanced);
  const ctxFields = currentRule.materials?.context_fields || ['source_type'];
  const maxPages = currentRule.materials?.max_pages || 8;

  function load(nextRuleId, nextVersion, nextDate, rawMeta, nextPages) {
    const spec = catalogById[nextRuleId] || FALLBACK_B001;
    const { formMeta, extraJson: extra } = splitMetadata(rawMeta, spec);
    setRule(nextRuleId);
    setVersion(nextVersion || spec.default_version || '3.0');
    setReviewDate(nextDate || today());
    setMeta(formMeta);
    setJsonDrafts({});
    setExtraJson(extra);
    setPages(nextPages || []);
    setMode('local');
    setAnnotation('');
    setTarget(0);
    setError('');
    save(null);
  }

  useEffect(() => {
    if (!restore) return;
    const { submission: d, pages: items } = restore;
    const rid = d.rule_id || 'B001';
    const rawMeta = extractLegacyMetadata(d);
    load(rid, d.version || '3.0', d.review_date || today(), rawMeta, items);
    setMode(d.mode === 'live' ? 'local' : d.mode || 'local');
    setAnnotation(d.annotation?.field || '');
    setTarget((d.annotation?.page_number || 1) - 1);
  }, [restore, catalog.length]);

  useEffect(() => {
    if (supportsRouteMode) {
      request('/image-review/modes')
        .then(setAvailable)
        .catch((e) => setError(e.message));
    }
  }, [supportsRouteMode]);

  function changeField(key, val) {
    setMeta((m) => setNested(m, key, val));
    save(null);
  }

  function changeJsonDraft(key, text) {
    setJsonDrafts((d) => ({ ...d, [key]: text }));
    save(null);
  }

  function updatePage(i, k, v) {
    save(null);
    setPages((old) => old.map((p, j) => (j === i ? { ...p, [k]: v } : p)));
  }

  function addFiles(files) {
    try {
      validateFiles([...pages.map((p) => p.file), ...files], maxPages);
      setError('');
      save(null);
      const defaultRole = currentRule.materials?.default_role || 'package_photos';
      const defaultFront = ctxFields.includes('is_standard_front_view');
      setPages([
        ...pages,
        ...files.map((file, i) => ({
          file,
          material_id: '',
          role: defaultRole,
          source: 'unknown',
          page_index: pages.length + i + 1,
          standard_front: defaultFront ? false : undefined,
          face_id: '',
          document_id: '',
          component_id: '',
          context: null,
        })),
      ]);
    } catch (e) {
      setError(e.message);
    }
  }

  async function loadExample() {
    setBusy('读取样例');
    setError('');
    try {
      const data = await request(
        `/image-review/example?sample=public&rule_id=${encodeURIComponent(rule)}`,
      );
      const rawMeta = data.metadata || extractLegacyMetadata(data);
      load(
        data.rule_id || rule,
        data.version,
        data.review_date,
        rawMeta,
        data.pages.map(decodePage),
      );
    } catch (e) {
      setError(e.message);
    } finally {
      setBusy('');
    }
  }

  async function submit(e) {
    e.preventDefault();
    if (busy || !pages.length) return;
    if (!currentRule.supported) {
      setError(currentRule.unsupported_reason || '当前规则暂不支持在线审核。');
      return;
    }
    setBusy('正在审核');
    setError('');
    save(null);
    try {
      let mergedMeta = structuredClone(meta);
      for (const [k, raw] of Object.entries(jsonDrafts)) {
        const trimmed = (raw || '').trim();
        if (!trimmed) {
          mergedMeta = setNested(mergedMeta, k, undefined);
        } else {
          try {
            mergedMeta = setNested(mergedMeta, k, JSON.parse(trimmed));
          } catch {
            throw Error(`高级字段 ${k} 的 JSON 格式无效，请检查语法。`);
          }
        }
      }
      if (extraJson.trim()) {
        let extraObj;
        try {
          extraObj = JSON.parse(extraJson);
        } catch {
          throw Error('附加申报字段（JSON）格式无效，请检查语法。');
        }
        if (!extraObj || typeof extraObj !== 'object' || Array.isArray(extraObj)) {
          throw Error('附加申报字段必须为 JSON 对象。');
        }
        for (const [k, v] of Object.entries(extraObj)) {
          if (
            k === 'scenario' &&
            v &&
            typeof v === 'object' &&
            mergedMeta.scenario &&
            typeof mergedMeta.scenario === 'object'
          ) {
            mergedMeta.scenario = { ...v, ...mergedMeta.scenario };
          } else if (!(k in mergedMeta)) {
            mergedMeta[k] = v;
          }
        }
      }

      const materials = await Promise.all(
        pages.map(async (p) => {
          const item = {
            role: p.role,
            source: p.source || 'unknown',
            page_index: Number(p.page_index),
            image: await encodeFile(p.file),
          };
          if (p.material_id && p.material_id.trim())
            item.material_id = p.material_id.trim();
          if (p.standard_front != null) item.standard_front = !!p.standard_front;
          if (p.face_id) item.face_id = p.face_id;
          if (p.document_id) item.document_id = p.document_id;
          if (p.component_id) item.component_id = p.component_id;
          if (p.context && typeof p.context === 'object') item.context = p.context;
          return item;
        }),
      );

      const payload = {
        rule_id: rule,
        version,
        review_date: reviewDate,
        metadata: mergedMeta,
        pages: materials,
      };
      if (supportsRouteMode) payload.mode = mode;
      if (supportsAnnotation && annotation) {
        payload.annotation = { field: annotation, page_number: target + 1 };
      }

      const result = await request('/image-review', {
        method: 'POST',
        headers: { 'Content-Type': 'application/json' },
        body: JSON.stringify(payload),
      });
      save({ result, pages });
    } catch (e) {
      setError(e.message);
    } finally {
      setBusy('');
    }
  }

  const ruleRoles = currentRule.materials?.roles || ['package_photos'];
  const roleChoicesFor = (currentRole) => {
    const keys = [...new Set([...ruleRoles, currentRole, ...Object.keys(roles).filter((k) => k !== 'declared_metadata')])].filter(Boolean);
    return Object.fromEntries(keys.map((k) => [k, roles[k] || k]));
  };

  return (
    <div className="online-layout">
      <form className="sheet input-sheet" onSubmit={submit}>
        <header className="sheet-head">
          <Icon name="review" />
          <h2>审核工作单</h2>
          {currentRule.has_public_example && (
            <button
              type="button"
              className="text-btn push"
              onClick={loadExample}
              disabled={!!busy}
            >
              填入真实样例
            </button>
          )}
        </header>
        <fieldset className="editor" disabled={!!busy}>
          <section>
            <div className="line">
              <h3>审核规则</h3>
              <small className="push muted">
                可用 {catalog.filter((c) => c.supported).length}/{catalog.length} 条
              </small>
            </div>
            <div className="rule-picker-bar">
              <input
                type="search"
                aria-label="筛选规则"
                placeholder="搜索规则编号或名称（如 R007、型号）"
                value={ruleQuery}
                onChange={(e) => setRuleQuery(e.target.value)}
              />
              <select
                aria-label="规则分类"
                value={categoryFilter}
                onChange={(e) => setCategoryFilter(e.target.value)}
              >
                <option value="">全部分类</option>
                {categories.map((c) => (
                  <option key={c} value={c}>
                    {c}
                  </option>
                ))}
              </select>
            </div>
            <select
              aria-label="审核规则"
              value={rule}
              onChange={(e) => {
                const nextId = e.target.value;
                const spec = catalogById[nextId] || FALLBACK_B001;
                load(nextId, spec.default_version, today(), {}, []);
                setResetKey((k) => k + 1);
              }}
            >
              {!filteredCatalog.some((c) => c.rule_id === rule) && (
                <option value={rule}>
                  {currentRule.rule_id} · {currentRule.title}
                </option>
              )}
              {filteredCatalog.map((item) => (
                <option
                  key={item.rule_id}
                  value={item.rule_id}
                  disabled={!item.supported}
                >
                  {item.rule_id} · {item.title}
                  {!item.supported ? '（未构建）' : ''}
                </option>
              ))}
            </select>
            {currentRule.rule_text && (
              <details className="rule-brief">
                <summary>
                  {currentRule.category} · 版本 {version} ·{' '}
                  {currentRule.rule_text.slice(0, 48)}
                  {currentRule.rule_text.length > 48 ? '…' : ''}
                </summary>
                <p className="muted">{currentRule.rule_text}</p>
              </details>
            )}
            <TaskImport
              key={resetKey}
              catalogById={catalogById}
              load={load}
              onError={setError}
            />
          </section>

          <section>
            <h3>商品申报</h3>
            <div className="form-grid">
              {primaryFields.map((field) => (
                <FieldInput
                  key={field.key}
                  field={field}
                  value={getNested(meta, field.key)}
                  onChange={(val) => changeField(field.key, val)}
                  jsonDraft={jsonDrafts[field.key]}
                  onJsonDraft={changeJsonDraft}
                />
              ))}
              <label>
                审核日期
                <input
                  type="date"
                  required
                  value={reviewDate}
                  onChange={(e) => {
                    setReviewDate(e.target.value);
                    save(null);
                  }}
                />
              </label>
            </div>
          </section>

          <section>
            <div className="line">
              <h3>商品材料</h3>
              <small className="push muted">
                推荐：
                {ruleRoles.map((r) => roles[r] || r).join(' / ')}
              </small>
            </div>
            <label className="upload-drop">
              <Icon name="upload" size={20} />
              <span>点击选择 PNG / JPEG 图片（最多 {maxPages} 页）</span>
              <input
                type="file"
                accept="image/png,image/jpeg"
                multiple={maxPages > 1}
                onChange={(e) => {
                  addFiles(Array.from(e.target.files));
                  e.target.value = '';
                }}
              />
            </label>
            {pages.length > 0 && (
              <div className="material-list">
                {pages.map((p, i) => (
                  <div className="material-card" key={i}>
                    <Preview file={p.file} />
                    <div className="material-fields">
                      <div className="line">
                        <strong>
                          {p.material_id || `材料 ${i + 1}`}
                        </strong>
                        <small className="muted">{p.file?.name}</small>
                        <button
                          type="button"
                          className="text-btn push"
                          onClick={() => {
                            save(null);
                            setPages(pages.filter((_, j) => j !== i));
                          }}
                        >
                          移除
                        </button>
                      </div>
                      <div className="form-grid compact">
                        <label>
                          材料类型
                          <select
                            value={p.role}
                            onChange={(e) => updatePage(i, 'role', e.target.value)}
                          >
                            {options(roleChoicesFor(p.role))}
                          </select>
                        </label>
                        <label>
                          材料来源
                          <select
                            value={p.source}
                            onChange={(e) => updatePage(i, 'source', e.target.value)}
                          >
                            {options(sources)}
                          </select>
                        </label>
                        <label>
                          页码
                          <input
                            type="number"
                            min={1}
                            max={10000}
                            value={p.page_index}
                            onChange={(e) =>
                              updatePage(i, 'page_index', Number(e.target.value))
                            }
                          />
                        </label>
                        {(ctxFields.includes('face_id') || p.face_id) && (
                          <label>
                            检查面
                            <select
                              value={p.face_id || ''}
                              onChange={(e) =>
                                updatePage(i, 'face_id', e.target.value)
                              }
                            >
                              {FACE_CHOICES.map(([v, t]) => (
                                <option key={v} value={v}>
                                  {t}
                                </option>
                              ))}
                            </select>
                          </label>
                        )}
                        {(ctxFields.includes('document_id') || p.document_id) && (
                          <label>
                            文件编号
                            <input
                              placeholder="如 DOC-1"
                              value={p.document_id || ''}
                              onChange={(e) =>
                                updatePage(i, 'document_id', e.target.value)
                              }
                            />
                          </label>
                        )}
                        {(ctxFields.includes('component_id') || p.component_id) && (
                          <label>
                            组件编号
                            <input
                              placeholder="如 A"
                              value={p.component_id || ''}
                              onChange={(e) =>
                                updatePage(i, 'component_id', e.target.value)
                              }
                            />
                          </label>
                        )}
                      </div>
                      {(ctxFields.includes('is_standard_front_view') ||
                        p.standard_front) && (
                        <label className="check-inline">
                          <input
                            type="checkbox"
                            checked={!!p.standard_front}
                            onChange={(e) =>
                              updatePage(i, 'standard_front', e.target.checked)
                            }
                          />
                          <span>标准正视图</span>
                        </label>
                      )}
                    </div>
                  </div>
                ))}
              </div>
            )}
          </section>

          <section>
            <details>
              <summary>高级选项 · 版本 {version}</summary>
              <div className="advanced-stack">
                {currentRule.versions.length > 1 ? (
                  <label>
                    规则版本
                    <select
                      value={version}
                      onChange={(e) => {
                        setVersion(e.target.value);
                        save(null);
                      }}
                    >
                      {currentRule.versions.map((v) => (
                        <option key={v} value={v}>
                          {v}
                        </option>
                      ))}
                    </select>
                  </label>
                ) : (
                  <p className="muted">当前规则版本：{version}</p>
                )}

                {supportsRouteMode && (
                  <>
                    <label>
                      识别方式
                      <select
                        value={mode}
                        onChange={(e) => {
                          save(null);
                          setMode(e.target.value);
                        }}
                      >
                        {Object.entries(modes).map(([v, t]) => (
                          <option
                            key={v}
                            value={v}
                            disabled={v !== 'local' && !available[v]}
                          >
                            {t}
                          </option>
                        ))}
                      </select>
                    </label>
                    {mode === 'live' && (
                      <p className="muted">
                        开始审核将把图片发送到已配置的在线服务，可能产生费用。
                      </p>
                    )}
                  </>
                )}

                {supportsAnnotation && pages.length > 0 && (
                  <div className="form-grid">
                    <label>
                      附加字段标注
                      <select
                        value={annotation}
                        onChange={(e) => {
                          setAnnotation(e.target.value);
                          save(null);
                        }}
                      >
                        <option value="">不标注</option>
                        <option value="型号">型号</option>
                        <option value="材料编号">材料编号</option>
                      </select>
                    </label>
                    {annotation && (
                      <label>
                        标注目标页
                        <select
                          value={target}
                          onChange={(e) => {
                            setTarget(Number(e.target.value));
                            save(null);
                          }}
                        >
                          {pages.map((p, i) => (
                            <option key={i} value={i}>
                              {p.material_id || `page-${i + 1}`} · 第 {p.page_index} 页
                            </option>
                          ))}
                        </select>
                      </label>
                    )}
                  </div>
                )}

                {advancedFields.map((field) => (
                  <FieldInput
                    key={field.key}
                    field={field}
                    value={getNested(meta, field.key)}
                    onChange={(val) => changeField(field.key, val)}
                    jsonDraft={jsonDrafts[field.key]}
                    onJsonDraft={changeJsonDraft}
                  />
                ))}

                {pages.length > 0 && (
                  <div className="field-block">
                    <span className="field-label">自定义材料编号（material_id）</span>
                    <div className="form-grid compact">
                      {pages.map((p, i) => (
                        <label key={i}>
                          第 {i + 1} 项编号
                          <input
                            placeholder={`page-${i + 1}`}
                            value={p.material_id || ''}
                            onChange={(e) =>
                              updatePage(i, 'material_id', e.target.value)
                            }
                          />
                        </label>
                      ))}
                    </div>
                  </div>
                )}

                <label className="field-block">
                  附加申报字段（JSON）
                  <small className="muted">
                    保留 JSONL 导入的嵌套字段或扩展属性（如 scenario、designated_regions、exception_list）
                  </small>
                  <textarea
                    rows={3}
                    className="mono-input"
                    value={extraJson}
                    placeholder="{}"
                    onChange={(e) => {
                      setExtraJson(e.target.value);
                      save(null);
                    }}
                  />
                </label>
              </div>
            </details>
          </section>

          {error && <p role="alert">{error}</p>}

          <div className="submit-bar">
            <button
              type="submit"
              className="primary"
              disabled={!!busy || !pages.length || !currentRule.supported}
            >
              {busy
                ? busy === '正在审核' && elapsedSec > 0
                  ? `${busy}（已耗时 ${elapsedSec.toFixed(1)}s）…`
                  : busy + '…'
                : '开始审核'}
            </button>
            <button
              type="button"
              onClick={() => {
                load(rule, version, today(), {}, []);
                setResetKey((k) => k + 1);
              }}
            >
              清空重填
            </button>
          </div>
        </fieldset>
      </form>
      <AuditReport
        result={saved?.result}
        pages={saved?.pages || pages}
        busy={busy === '正在审核'}
      />
    </div>
  );
}
