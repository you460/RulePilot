import {currentSetting,saveSetting} from '../workspaceSettings.js';
import React, { useRef, useState } from 'react';
import {unpackRules,packRules} from '../ruleStorage.js';
import { inspectAdvancedRules } from '../ruleImport.js';

function ImportDiagnostics({attempt}) {
  const [filter,setFilter] = useState('all');
  const {name,rows,rules,errors,missing} = attempt;
  const visible = filter==='failed' ? errors : filter==='valid' ? rules : rows;
  return <section className="panel" aria-label="导入诊断">
    <h2>导入诊断 · {name}</h2>
    <p role="alert">{missing.length ? '本批缺少有效成员，请修复后重新选择文件。' : '已导入 60 个有效成员，异常行保留如下。'}</p>
    <p>输入 {rows.length} 行 · 合法 {rules.length} 行 · 失败 {errors.length} 行</p>
    <p>每个非空输入行计一次。同一 ID 使用首条有效记录。</p>
    {missing.length>0 && <details><summary>缺少有效规则 {missing.length} 项</summary>
      <p>以下 ID 没有合法记录，缺项单独统计。{missing.join('、')}</p></details>}
    <label>筛选输入行 <select value={filter} onChange={event=>setFilter(event.target.value)}>
      <option value="all">全部</option><option value="failed">仅失败</option><option value="valid">仅合法</option>
    </select></label>
    {visible.length===0 && <p>没有符合筛选条件的行。</p>}
    <ul>{visible.map(row=><li key={row.line}>
      {row.code ? <>第 {row.line} 行 · {row.id || 'ID 未识别'} · <code>{row.code}</code> · {row.reason}</> :
        <details><summary>第 {row.line} 行 · {row.id} · {row.version} · {row.title}</summary>
          <p style={{whiteSpace:'pre-wrap'}}>{row.text}</p></details>}
    </li>)}</ul>
  </section>;
}

export default function RuleImport() {
  const [initial]=useState(()=>{
    try { return {batch:unpackRules(currentSetting('rules'))}; }
    catch { return {error:'无法恢复已保存的规则，请重新选择完整规则文件。'}; }
  });
  const [batch,setBatch] = useState(initial.batch);
  const [message,setMessage] = useState(initial.error || '');
  const [busy,setBusy] = useState(false);
  const [query,setQuery] = useState('');
  const [selected,setSelected] = useState(initial.batch?.rules[0].id || '');
  const [attempt,setAttempt] = useState(null);
  const serial = useRef(0);
  const active = batch?.rules.find(r => r.id === selected);
  const needle = query.trim().toLowerCase();
  const visible = batch?.rules.filter(r => (r.id+' '+r.title).toLowerCase().includes(needle));
  async function choose(event) {
    const file=event.target.files[0];
    event.target.value='';
    if (!file) return;
    const token=++serial.current;
    setBusy(true); setMessage('');
    try {
      const raw = new TextDecoder('utf-8',{fatal:true}).decode(await file.arrayBuffer());
      const result=inspectAdvancedRules(raw);
      if (token!==serial.current) return;
      if (result.missing.length) {
        setAttempt({...result,name:file.name,token});
        return;
      }
      const rules = result.rules;
      try { await saveSetting('rules',packRules(file.name,rules)); }
      catch (error) { setMessage(error.message); return; }
      setAttempt(result.errors.length ? {...result,name:file.name,token} : null);
      setBatch({name:file.name,rules}); setSelected(rules[0].id); setQuery('');
    } catch(e) {
      if (token===serial.current) { setAttempt(null); setMessage(file.name+'：'+e.message+'。请重新选择完整的 UTF-8 进阶规则 JSONL。'); }
    } finally { if (token===serial.current) setBusy(false); }
  }
  return <><section className="panel"><h2>导入进阶规则原文</h2>
    <label>选择本地规则文件 <input type="file" accept=".jsonl" onChange={choose}/></label>
    <p className="muted">选择规则包中的「进阶规则60条.jsonl」。此处浏览原文，执行能力由另行构建的产物决定。</p>
    {busy && <p role="status">正在读取…</p>}{message && <p role="alert">{message}</p>}
  </section>{attempt && <ImportDiagnostics key={attempt.token} attempt={attempt}/>}
  {batch && <><section className="panel"><h2>已导入 {batch.rules.length} 条规则</h2><p>活动规则来源：{batch.name}</p>
    <label>按 ID 或标题查找 <input value={query} onChange={e=>setQuery(e.target.value)}/></label>
    {visible.length ? <ul className="rule-index">{visible.map(r=><li key={r.id}><button type="button"
      aria-pressed={selected===r.id} onClick={()=>setSelected(r.id)}>{r.id} · {r.version} · {r.title}</button></li>)}</ul> : <p>没有匹配的规则。</p>}
  </section>{active && <article className="panel" aria-label="规则原文"><h2>{active.id} · {active.title}</h2>
    <p>版本 {active.version} · 来源：{batch.name} 第 {active.line} 行的 version 字段</p>
    <p style={{whiteSpace:'pre-wrap'}}>{active.text}</p></article>}</>}</>;
}
