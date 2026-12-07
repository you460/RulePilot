import FeedbackIteration from './FeedbackIteration.jsx';
import React, {useEffect, useRef, useState} from 'react';
import {API_BASE_URL} from '../api.js';

const url = API_BASE_URL + '/releases';

async function read(url, options) {
  const response = await fetch(url, {cache:'no-store', ...options});
  const data = await response.json();
  if (!response.ok) throw Error(typeof data.detail === 'string' ? data.detail : '版本请求失败');
  return data;
}

export default function ReleaseSelection() {
  const [items, setItems] = useState(null);
  const [error, setError] = useState('');
  const [busy, setBusy] = useState(false);
  const inFlight = useRef(false);
  useEffect(() => {
    let current = true;
    read(url).then(data => { if (current) setItems(data.items); })
      .catch(e => { if (current) setError(e.message); });
    return () => {current = false;};
  }, []);
  async function select(item, target) {
    if (inFlight.current) return;
    inFlight.current = true; setBusy(true); setError('');
    try {
      const updated = await read(url + '/' + item.id + '/select', {
        method:'POST', headers:{'Content-Type':'application/json'},
        body:JSON.stringify({target, revision:item.revision}),
      });
      setItems(prev => prev.map(r => r.id === updated.id ? updated : r));
    } catch (e) {
      setError(e.message);
      try { setItems((await read(url)).items); } catch { /* Keep the last visible selection. */ }
    } finally { inFlight.current = false; setBusy(false); }
  }
  return <section className="panel"><h2>版本发布</h2><FeedbackIteration/><h3>已评估的本机候选</h3>
    {error && <p role="alert">{error}</p>}
    {items?.length === 0 && <p>尚无本机发布记录。完成基线和候选的两组评估后，可用 evaluation/register_release.py 登记。</p>}
    {items === null && !error && <p role="status">正在读取发布记录…</p>}
    {items?.map(item => <article key={item.id} style={{overflowWrap:'anywhere'}}>
      <h3>候选 {item.id.slice(0,12)}</h3>
      <dl><dt>活动产物</dt><dd>{item.active === 'baseline' ? '基线' : '候选'} · <code>{item[item.active]}</code></dd>
        <dt>反馈样本联合正确</dt><dd>{item.gate.repair.baseline_correct} → {item.gate.repair.candidate_correct} / {item.gate.repair.all}</dd>
        <dt>保护样本新增错误</dt><dd>{item.gate.protection.new_wrong} / {item.gate.protection.all}</dd>
        <dt>本机激活门槛</dt><dd>{item.gate.eligible ? '通过' : '未通过'}</dd></dl>
      <button disabled={busy || item.active === 'candidate' || !item.gate.eligible}
        onClick={() => select(item,'candidate')}>激活候选</button>
      <button disabled={busy || item.active === 'baseline'} onClick={() => select(item,'baseline')}>回滚至基线</button>
      <details><summary>运行标识</summary><p>发布 ID <code>{item.id}</code></p><p>基线 SHA-256 <code>{item.baseline}</code></p>
        <p>候选 SHA-256 <code>{item.candidate}</code></p><p>选择修订号 {item.revision}</p></details>
    </article>)}
  </section>;
}


