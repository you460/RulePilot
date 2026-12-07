import React, { useEffect, useState } from 'react';
import { referencedClauses, verifyTrace } from '../ruleTrace.js';

export default function RuleTrace({ prediction }) {
  const [files,setFiles] = useState(null);
  const [receipt,setReceipt] = useState(null);
  const [read,setRead] = useState(null);
  useEffect(() => {
    let current = true;
    if (files?.length) verifyTrace(files,receipt,prediction)
      .then(result => { if (current) setRead({files,receipt,prediction,result}); })
      .catch(e => { if (current) setRead({files,receipt,prediction,error:e.message}); });
    return () => { current = false; };
  }, [files,receipt,prediction]);
  const state = read?.files === files && read.receipt === receipt && read.prediction === prediction ? read : null;
  const result = state?.result;
  const clauses = result && referencedClauses(prediction.reason,result.record.rule_text,prediction.evidence);
  return <details className="rule-trace"><summary>查看本次预测的规则原文</summary>
    <label>构建目录 <input type="file" webkitdirectory="" onChange={e=>setFiles(Array.from(e.target.files))}/></label>
    <label>构建时另存的外部收据（可选） <input type="file" accept=".json" onChange={e=>setReceipt(e.target.files[0] || null)}/></label>
    {state?.error && <p role="alert">{state.error}。请重新选择对应构建或收据。</p>}
    {files?.length > 0 && !state && <p role="status">正在核对产物文件…</p>}
    {result && <article style={{overflowWrap:'anywhere'}}>
      <h3>{prediction.rule_id} {prediction.rule_version} · {result.record.title}</h3>
      <p>{result.received ? '已匹配所选外部收据；可信度取决于收据是否独立保存及其来源。' : '仅核对包内一致性，尚无独立可信收据。'}</p>
      <p>构建登记来源 {result.source} · 本次原文 {result.recordPath}</p>
      <h4>预测理由引用的条款</h4>
      {clauses.length ? clauses.map(line=><p key={line}>{line}</p>) : <p>请展开完整原文核对本次判断。</p>}
      <details><summary>完整规则原文</summary><p style={{whiteSpace:'pre-wrap'}}>{result.record.rule_text}</p></details>
      <details><summary>核对的 SHA-256 摘要</summary><dl>
        <dt>整个所选目录的相对路径与文件摘要表</dt><dd>{result.root}</dd>
        <dt>本版本条目内的相对路径与文件摘要表</dt><dd>{result.entryHash}</dd>
        <dt>record.json 原始字节</dt><dd>{result.rawHash}</dd>
        <dt>rule_text 原文 UTF-8 字节</dt><dd>{result.textHash}</dd>
      </dl></details>
    </article>}
  </details>;
}
