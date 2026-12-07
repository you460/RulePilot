// The official advanced package contains one record for each of these IDs.
const ids = Array.from({length:60}, (_, i) => 'R' + String(i + 1).padStart(3, '0'));

function inspectLine(source, line, firstSeen) {
  let record;
  try { record = JSON.parse(source); }
  catch { return {line, id:null, code:'invalid_json', reason:'JSON 格式错误'}; }
  const id = typeof record?.rule_id === 'string' ? record.rule_id : null;
  const problem = (code, reason) => ({line, id, code, reason});
  if (!ids.includes(id)) return problem('invalid_rule_id', '需要 R001 至 R060 的 rule_id');
  if (firstSeen.has(id))
    return problem('duplicate_id', '重复 ID '+id+'，首次出现在第 '+firstSeen.get(id)+' 行');
  if (typeof record.version !== 'string' || !/^\d+(?:\.\d+)+$/.test(record.version))
    return problem('invalid_version', id+' 缺少有效的规则版本 version');
  for (const key of ['title','rule_text']) {
    if (typeof record[key] !== 'string' || !record[key].trim())
      return problem('missing_'+key, id+' 缺少 '+key);
  }
  firstSeen.set(id, line);
  return {line, id, version:record.version, title:record.title, text:record.rule_text};
}

export function inspectAdvancedRules(raw) {
  const firstSeen = new Map();
  const records = new Map();
  const rows = [];
  for (const [i, source] of raw.replace(/^\uFEFF/, '').split(/\r?\n/).entries()) {
    if (!source.trim()) continue;
    const row = inspectLine(source, i+1, firstSeen);
    rows.push(row);
    if (!row.code) records.set(row.id, row);
  }
  const errors = rows.filter(row => row.code);
  const missing = ids.filter(id => !records.has(id));
  const rules = ids.filter(id => records.has(id)).map(id => records.get(id));
  return {rows, errors, missing, rules, complete:!errors.length && !missing.length};
}

export function parseAdvancedRules(raw) {
  const {errors, missing, rules} = inspectAdvancedRules(raw);
  if (errors.length) throw Error('第 '+errors[0].line+' 行 '+errors[0].reason);
  if (missing.length) throw Error('缺少 '+missing.length+' 条规则：'+missing.join('、'));
  return rules;
}
