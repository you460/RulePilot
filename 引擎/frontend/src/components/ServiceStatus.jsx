import React, { useEffect, useState } from 'react';
import { api } from '../api.js';

export default function ServiceStatus() {
  const [state, setState] = useState({ status: 'loading' });
  const [attempt, setAttempt] = useState(0);
  useEffect(() => {
    const controller = new AbortController();
    let active = true;
    setState({ status: 'loading' });
    api.health({ signal: controller.signal })
      .then(data => { if (active) setState({ status: 'success', data }); })
      .catch(error => {
        if (active) setState({ status: 'error', message: error.kind === 'timeout'
          ? '连接超时，请确认本机后端已启动。' : '连接检查失败，请检查启动窗口，并使用其中显示的工作台地址。' });
      });
    return () => { active = false; controller.abort(); };
  }, [attempt]);
  return <section className="service" aria-label="服务连接状态">
    <div role="status" aria-live="polite" className={'status ' + state.status}>
      <span className="dot" aria-hidden="true"/>
      <span>{state.status === 'loading' ? '正在连接后端' : state.status === 'success'
        ? state.data.service + ' · API ' + state.data.version : state.message}</span>
    </div>
    <button onClick={() => setAttempt(n => n + 1)} disabled={state.status === 'loading'}>重新检测</button>
    <small>健康连接不代表任务已审核或数据库可写。</small>
  </section>;
}
