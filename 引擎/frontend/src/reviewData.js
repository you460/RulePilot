import { API_BASE_URL } from './api.js';

export const labels = {
  pass: '通过',
  reject: '拒绝',
  ambiguous: '待澄清',
  error: '执行失败',
  draft: '待审核',
};
export const scopes = {
  applicable: '适用',
  not_applicable: '不适用',
  unknown: '适用性未知',
};
export const roles = {
  package_photos: '包装图片',
  certificate_pages: '证明文件',
  instruction_photos: '说明书',
  product_photos: '商品实拍',
  tag_photos: '附签图片',
  declared_metadata: '商品申报信息',
};
export const sources = {
  photo: '实拍',
  design: '设计稿',
  render: '渲染图',
  unknown: '未知',
};
export const fields = {
  market: '销售市场',
  category: '商品类别',
  power_mode: '供电方式',
  declared_model: '申报型号',
  old_model: '原件旧型号',
  declared_material_number: '申报材料编号',
  package_longest_edge_mm: '包装最长边（毫米）',
  declared_height_cm: '申报高度（厘米）',
  declared_capacity_ml: '申报容量（mL）',
  declared_quantity: '申报数量',
  declared_use: '申报用途',
  declared_color_name: '申报颜色',
  required_document_version: '指定文件版本',
  language_mode: '语言模式',
  expected_page_count: '规定总页数',
  target_field: '目标字段',
  withdrawal_date: '撤回日期',
  production_date: '生产日期',
  required_faces: '规定检查面',
  declared_component_models: '组件型号清单',
  review_date: '审核日期',
};
export const onlineRules = ['B001', 'R024', 'R027', 'R039'];
export const modes = {
  local: '本机识别',
  replay: '历史答卷回放',
  loopback: '本机测试服务',
  live: '授权在线模型',
};
export const dateText = (value) =>
  value
    ? new Date(value).toLocaleString('zh-CN', { hour12: false })
    : '时间未记录';

export function getNested(obj, path) {
  if (!obj || typeof obj !== 'object') return undefined;
  return path.split('.').reduce((cur, k) => (cur && typeof cur === 'object' ? cur[k] : undefined), obj);
}

export function setNested(obj, path, value) {
  const parts = path.split('.');
  const copy = { ...(obj || {}) };
  if (parts.length === 1) {
    if (value === undefined || value === '') delete copy[parts[0]];
    else copy[parts[0]] = value;
    return copy;
  }
  const [head, ...rest] = parts;
  const child = setNested(copy[head] && typeof copy[head] === 'object' ? copy[head] : {}, rest.join('.'), value);
  if (Object.keys(child).length) copy[head] = child;
  else delete copy[head];
  return copy;
}

export function summarizeDeclared(meta = {}) {
  if (!meta || typeof meta !== 'object') return '—';
  const parts = [];
  const skip = new Set(['material_context']);
  for (const [k, v] of Object.entries(meta)) {
    if (skip.has(k) || v == null || v === '') continue;
    if (k === 'declared_height_cm') parts.push(`${v} cm`);
    else if (k === 'package_longest_edge_mm') parts.push(`${v} mm`);
    else if (k === 'declared_capacity_ml') parts.push(`${v} mL`);
    else if (Array.isArray(v)) {
      const text = v
        .map((x) => (typeof x === 'object' && x ? x.model || x.component_id || JSON.stringify(x) : String(x)))
        .join('、');
      if (text) parts.push(`${fields[k] || k}: ${text}`);
    } else if (typeof v === 'object') {
      const sub = Object.entries(v)
        .filter(([, sv]) => sv != null && sv !== '')
        .map(([sk, sv]) => `${sk}=${typeof sv === 'boolean' ? (sv ? '是' : '否') : sv}`)
        .join('，');
      if (sub) parts.push(sub);
    } else {
      parts.push(fields[k] ? `${fields[k]}: ${v}` : `${k}: ${v}`);
    }
  }
  return parts.length ? parts.slice(0, 3).join(' · ') : '—';
}

export async function request(path, options) {
  const response = await fetch(API_BASE_URL + path, {
    cache: 'no-store',
    ...options,
  });
  let data;
  try {
    data = await response.json();
  } catch {
    throw Error('服务未返回有效数据，请检查工作台连接。');
  }
  if (!response.ok)
    throw Error(
      typeof data.detail === 'string'
        ? data.detail
        : '请求未完成（' + response.status + '）',
    );
  return data;
}
export function encodeFile(file) {
  return new Promise((resolve, reject) => {
    const reader = new FileReader();
    reader.onload = () => resolve(reader.result.split(',')[1]);
    reader.onerror = () => reject(Error('无法读取所选文件。'));
    reader.readAsDataURL(file);
  });
}
export function decodePage(page, index) {
  const bytes = Uint8Array.from(atob(page.image), (c) => c.charCodeAt(0));
  const jpeg = bytes[0] === 255;
  const { image, ...rest } = page;
  return {
    ...rest,
    material_id: rest.material_id || '',
    source: rest.source || rest.context?.source_type || 'unknown',
    standard_front:
      rest.standard_front != null
        ? !!rest.standard_front
        : rest.context?.is_standard_front_view === true,
    face_id: rest.face_id ?? rest.context?.face_id ?? '',
    document_id: rest.document_id ?? rest.context?.document_id ?? '',
    component_id: rest.component_id ?? rest.context?.component_id ?? '',
    context: rest.context || null,
    file: new File([bytes], '材料-' + (index + 1) + (jpeg ? '.jpg' : '.png'), {
      type: jpeg ? 'image/jpeg' : 'image/png',
    }),
  };
}
export function download(value, name) {
  const blob = new Blob(
    [JSON.stringify(value, null, name.endsWith('.jsonl') ? 0 : 2) + '\n'],
    { type: 'application/json;charset=utf-8' },
  );
  const url = URL.createObjectURL(blob);
  const a = document.createElement('a');
  a.href = url;
  a.download = name;
  a.click();
  setTimeout(() => URL.revokeObjectURL(url), 30000);
}
export function factText(fact = '') {
  if (!/^Supplied (material observation|record): /.test(fact))
    return fact.replace(/^[a-z0-9_]+: [^;]+; /, '');
  try {
    const r = JSON.parse(fact.slice(fact.indexOf(': ') + 2));
    return (
      [
        ['型号', r.model?.value],
        ['材料编号', r.material_number?.value],
        ['覆盖型号', r.covered_models?.join('、')],
        ['有效起始日', r.start_date?.value],
        ['有效截止日', r.end_date?.value],
      ]
        .filter(([, v]) => v != null)
        .map(([k, v]) => k + ' ' + v)
        .join(' · ') ||
      { certificate: '证明文件', package: '包装图片', tag: '附签' }[
        r.content_kind
      ] ||
      '材料记录'
    );
  } catch {
    return fact;
  }
}
