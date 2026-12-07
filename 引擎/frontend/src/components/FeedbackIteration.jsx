import React, {useRef, useState} from 'react';
import {API_BASE_URL} from '../api.js';

export default function FeedbackIteration() {
  const input = useRef(null);
  const [busy, setBusy] = useState(false);
  const [message, setMessage] = useState('');
  const [result, setResult] = useState(null);
  async function submit(event) {
    event.preventDefault();
    const file = input.current.files[0];
    if (!file || busy) return;
    setBusy(true); setMessage(''); setResult(null);
    try {
      if (file.size > 2000000) throw Error('反馈文件超过 2 MB');
      const res = await fetch(API_BASE_URL + '/releases/iterate', {
        method:'POST', headers:{'Content-Type':'application/octet-stream'}, body:file
      });
      const data = await res.json();
      if (!res.ok) throw Error(data.detail || '反馈处理失败');
      setResult(data);
    } catch (err) { setMessage(err.message); }
    finally { setBusy(false); }
  }
  return <section><h3>提交教师反馈</h3>
    <p>先将反馈集 tasks.jsonl 和图片按原目录放入工作区 runtime/iteration-input/repair，再选择绑定当前基线的反馈 JSON。</p>
    <form onSubmit={submit}><label>反馈包 <input ref={input} type="file" accept=".json" required disabled={busy}/></label>
      <button disabled={busy}>{busy ? '正在生成候选…' : '生成迭代候选'}</button></form>
    {message && <p role="alert">{message}</p>}
    {result && <div role="status" style={{overflowWrap:'anywhere'}}><p>候选已生成 · {result.action === 'changed' ? '策略已更新' : '策略无变化'}</p>
      <details><summary>版本与迭代记录</summary><p>基线 {result.baseline}<br/>候选 {result.candidate}<br/>{result.report}</p></details>
      <ul>{result.decisions.map(d=><li key={d.packet_id}>{d.packet_id} · {({accept:'采纳',reject:'拒绝',defer:'待澄清'})[d.decision]} · {d.reason}
        {' '}{d.rule_citations.map(c=>[c.rule_id,c.version,(c.clauses||[]).join('、')].filter(Boolean).join(' ')).join('；')}</li>)}</ul>
      <p>完成反馈集与保护集验证后，可在下方选择已登记的版本。</p></div>}
  </section>;
}
