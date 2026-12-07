const text = v => typeof v === 'string' && v.trim().length > 0;
export function parseRows(raw, kind) {
  const ids = new Set();
  const rows = [];
  for (const [i, line] of raw.split(/\r?\n/).entries()) {
    if (!line.trim()) continue;
    let r;
    try { r = JSON.parse(line); } catch { throw Error('第 ' + (i + 1) + ' 行 JSON 无效'); }
    const valid = r && [r.audit_unit_id, r.rule_id, r.rule_version].every(text) &&
      (kind === 'tasks' ? Array.isArray(r.materials) && r.materials.every(m =>
        m && text(m.material_id) && Number.isInteger(m.page_index) && m.page_index > 0 && text(m.relative_path)) :
        text(r.artifact_version) && Array.isArray(r.evidence) && r.evidence.every(e =>
          e && text(e.material_id) && Number.isInteger(e.page_index) && e.page_index > 0 && typeof e.fact === 'string') &&
        [r.reason, r.reason_code, r.execution_status].every(text) &&
        (r.label === null || ['pass','reject','ambiguous'].includes(r.label)));
    if (!valid) throw Error('第 ' + (i + 1) + ' 行字段不符合所选文件类型');
    if (ids.has(r.audit_unit_id)) throw Error('审核单元 ID 重复：' + r.audit_unit_id);
    ids.add(r.audit_unit_id); rows.push(r);
  }
  if (!rows.length) throw Error('文件没有记录');
  return rows;
}

export function locate(pred, tasks, ref, files) {
  const task = tasks.find(t => t.audit_unit_id === pred.audit_unit_id);
  if (!task) throw Error('任务文件中找不到该审核单元');
  if (task.rule_id !== pred.rule_id || task.rule_version !== pred.rule_version) throw Error('任务与预测的规则或版本冲突');
  const matches = task.materials.filter(m => m.material_id === ref.material_id);
  if (matches.length !== 1) throw Error(matches.length ? '任务中材料 ID 冲突' : '任务中缺少该材料');
  const m = matches[0];
  if (m.page_index !== ref.page_index) throw Error('证据页码与任务登记的源页不一致');
  if (!['image/png','image/jpeg'].includes(m.media_type)) throw Error('当前仅支持 PNG 和 JPEG 源页图');
  if (/[\\:]/.test(m.relative_path) || m.relative_path.split('/').some(x => ['', '.', '..'].includes(x))) throw Error('材料相对路径无效');
  const found = files.filter(f => f.webkitRelativePath.split('/').slice(1).join('/') === m.relative_path);
  if (found.length !== 1) throw Error((found.length ? '文件路径冲突：' : '所选目录缺少：') + m.relative_path);
  const b = ref.bbox;
  if (b != null && !(Array.isArray(b) && b.length === 4 && b.every(n => Number.isFinite(n) && n >= 0 && n <= 1) && b[0]<b[2] && b[1]<b[3])) throw Error('区域坐标无效');
  return { material: m, file: found[0], box: b };
}
