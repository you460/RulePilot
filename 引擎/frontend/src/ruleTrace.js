const utf8 = new TextEncoder();
const decoder = new TextDecoder('utf-8', { fatal: true });
const fail = message => { throw new Error(message); };

// artifact_hash.canonical sorts object keys and retains array order.
function canonical(value) {
  if (Array.isArray(value)) return '[' + value.map(canonical).join(',') + ']';
  if (value && typeof value === 'object') return '{' + Object.keys(value).sort()
    .map(k => JSON.stringify(k) + ':' + canonical(value[k])).join(',') + '}';
  return JSON.stringify(value);
}

async function sha(bytes) {
  return Array.from(new Uint8Array(await crypto.subtle.digest('SHA-256', bytes)),
    n => n.toString(16).padStart(2, '0')).join('');
}
const digest = obj => sha(utf8.encode(canonical(obj)));

export async function verifyTrace(files, receipt, prediction) {
  const { rule_id: id, rule_version: version, artifact_version: artifact } = prediction;
  const advanced = /^R(?:00[1-9]|0[1-5][0-9]|060)$/.test(id) && version === '3.0';
  if (!advanced && !(id === 'B001' && ['3.0','3.1'].includes(version))) fail('无法核对此规则或版本的构建格式');
  const receiptKey = advanced ? id + '/' + version : version;
  const paths = new Map();
  for (const file of files) {
    const parts = file.webkitRelativePath.split('/');
    const path = parts.slice(1).join('/');
    if (parts.length < 2 || parts.some(p => !p || p === '.' || p === '..' || p.includes('\\')) || paths.has(path))
      fail('目录内路径冲突或无效');
    if (file.size > 1024 ** 3) fail('文件超出产物核验上限：' + path);
    paths.set(path, file);
  }
  const json = async path => {
    const file = paths.get(path);
    if (!file) fail('缺少产物文件：' + path);
    try { return JSON.parse(decoder.decode(await file.arrayBuffer())); }
    catch { fail('无法读取 JSON：' + path); }
  };
  const manifest = await json('artifact_manifest.json');
  const entries = manifest.entries?.filter(e => e.rule_id === id && e.rule_version === version);
  if (entries?.length !== 1) fail('清单缺少指定版本或有重复条目');
  const [entry] = entries;
  const path = 'engine/' + id + '/' + version;
  if (entry.artifact_version !== artifact || entry.path !== path) fail('预测的产物版本或条目路径与清单不符');
  const recordPath = path + '/rules/record.json';
  const record = await json(recordPath);
  const sop = await json(path + '/sop/sop.json');
  const executor = await json(path + '/engine/executor.json');
  const info = await json('build_info.json');
  const config = await json(path + '/policy/config.json');
  const runtime = await json(path + '/shared/runtime.json');
  const inventory = Object.create(null), subtree = Object.create(null);
  for (const [name,file] of paths) {
    const hash = await sha(await file.arrayBuffer());
    inventory[name] = hash;
    if (name.startsWith(path + '/')) subtree[name.slice(path.length + 1)] = hash;
  }
  const root = await digest(inventory);
  if (await digest(subtree) !== entry.sha256) fail('条目文件摘要与清单不符：' + path);
  if (receipt) {
    let r;
    try { r = JSON.parse(await receipt.text()); } catch { fail('外部收据无法解析'); }
    if (r?.status !== 'complete' || r.root_sha256 !== root ||
        !Array.isArray(r.artifact_versions) || !r.artifact_versions.some(pair =>
          Array.isArray(pair) && pair[0] === receiptKey && pair[1] === artifact)) fail('外部收据与目录根摘要或版本不符');
  }
  const {artifact_version, protocol_version, binding_format, config_sha256,
    runtime_sha256, source_record_sha256, ...descriptor} = executor;
  const identity = {executor:descriptor, protocol_version, binding_format, config, runtime,
    rule:record, official_sources:info.official_sources};
  if (binding_format !== 2 || artifact_version !== artifact || descriptor.rule_id !== id ||
      descriptor.rule_version !== version || record.rule_id !== id || record.version !== version ||
      artifact !== 'cli1-' + id.toLowerCase() + '-' + version + '-' + await digest(identity) ||
      config_sha256 !== await digest(config) || runtime_sha256 !== await digest(runtime))
    fail('规则记录、执行器或重算的产物版本不符');
  if (typeof record.rule_text !== 'string' || !record.rule_text.trim() || sop.rule_id !== id ||
      sop.rule_version !== version || sop.source_authority !== 'rules/record.json' ||
      !Object.hasOwn(info.official_sources,sop.source_file) || sop.rule_text !== record.rule_text ||
      source_record_sha256 !== await digest(record) || sop.source_record_sha256 !== source_record_sha256 ||
      sop.rule_text_sha256 !== await sha(utf8.encode(record.rule_text))) fail('SOP 来源与原文摘要无法核对');
  return {record, recordPath, source:sop.source_file, root, entryHash:entry.sha256,
    rawHash:inventory[recordPath], textHash:sop.rule_text_sha256, received:Boolean(receipt)};
}

export function referencedClauses(reason, text, evidence = []) {
  const quotes = evidence.map(row => row?.rule_quote).filter(q =>
    typeof q === 'string' && q.trim() && text.includes(q));
  const ref = /^B001\.(\d+)(?:-(\d+))?[:：]/.exec(reason);
  if (!ref) return [...new Set(quotes)];
  const numbered = text.split('\n').filter(line => {
    const n = /^(\d+)\.\s/.exec(line)?.[1];
    return n && +n >= +ref[1] && +n <= +(ref[2] || ref[1]);
  });
  return [...new Set([...numbered, ...quotes.filter(q => !numbered.some(line => line.includes(q)))])];
}
