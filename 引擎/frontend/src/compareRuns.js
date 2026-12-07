const outcomes = new Set(['pass', 'reject', 'ambiguous', 'error', 'invalid', 'missing', 'outside_scope']);
const decisive = new Set(['pass', 'reject', 'ambiguous']);
const digest = value => typeof value === 'string' && /^[a-f0-9]{64}$/.test(value);
const object = value => value != null && typeof value === 'object' && !Array.isArray(value);

function index(run) {
  if (run?.format !== 'rulepilot-comparison-run-v1' || !digest(run.root) ||
      !digest(run.input_sha256) || !digest(run.assessment_sha256) ||
      !object(run.versions) || !Object.keys(run.versions).length ||
      !Object.values(run.versions).every(v => typeof v === 'string' && v.length) ||
      !Array.isArray(run.units) || !run.units.length)
    throw Error('请选择由评估端导出的单版本对比文件。');
  const rows = new Map();
  for (const row of run.units) {
    if (!object(row) || typeof row.id !== 'string' || !row.id || rows.has(row.id) ||
        !outcomes.has(row.outcome) || typeof row.correct !== 'boolean' ||
        !Array.isArray(row.issues) || !row.issues.every(s => typeof s === 'string') ||
        !Array.isArray(row.records) || !row.records.every(r => object(r) &&
          ['rule_id','rule_version','artifact_version','label','applicability'].every(k => r[k] === null || typeof r[k] === 'string')))
      throw Error('对比文件的记录无效或审核单元重复。');
    if (!decisive.has(row.outcome) && row.correct) throw Error('未完成或无效的记录不能标为联合正确。');
    if (decisive.has(row.outcome)) {
      const [record] = row.records;
      if (row.records.length !== 1 || record.label !== row.outcome ||
          !['applicable','not_applicable','unknown'].includes(record.applicability) ||
          run.versions[record.rule_id+'@'+record.rule_version] !== record.artifact_version)
        throw Error('已完成记录的判定或产物版本与评估文件不一致。');
    }
    rows.set(row.id, row);
  }
  return rows;
}

export function compareRuns(baseline, candidate) {
  const before = index(baseline), after = index(candidate);
  if (baseline.input_sha256 !== candidate.input_sha256 || baseline.assessment_sha256 !== candidate.assessment_sha256)
    throw Error('两次运行需要使用相同的任务文件和评估答案。');
  const ids = [...new Set([...before.keys(), ...after.keys()])].sort();
  let scope = 0;
  const rows = ids.map(id => {
    const a = before.get(id), b = after.get(id);
    const inA = Boolean(a && a.outcome !== 'outside_scope'), inB = Boolean(b && b.outcome !== 'outside_scope');
    if (inA !== inB) throw Error('两份报告的评估范围不一致。');
    const row = {id, baseline:a?.records || [], candidate:b?.records || [], group:'excluded', decision_changed:null, issues:[]};
    if (!inA) { row.issues.push('outside_scope'); return row; }
    scope++;
    for (const [side,item] of [['baseline',a],['candidate',b]]) {
      if (!decisive.has(item.outcome))
        row.issues.push(...(item.issues.length ? item.issues : [item.outcome]).map(issue => side+'/'+issue));
    }
    row.group = a.correct === b.correct ? 'unchanged' : b.correct ? 'fixed' : 'new_error';
    if (!row.issues.length) {
      row.decision_changed = a.records[0].label !== b.records[0].label ||
        a.records[0].applicability !== b.records[0].applicability;
    }
    return row;
  });
  return {scope_count:scope,baseline_versions:baseline.versions,candidate_versions:candidate.versions,rows};
}
