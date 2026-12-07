import React, { useEffect, useState } from 'react';

export default function LoadPanel({ title, load, children }) {
  const [attempt, setAttempt] = useState(0);
  const [state, setState] = useState({});
  useEffect(() => {
    const controller = new AbortController();
    setState({});
    load(controller.signal).then(data => {
      if (!controller.signal.aborted) setState({ data });
    }).catch(error => {
      if (!controller.signal.aborted) setState({ error });
    });
    return () => controller.abort();
  }, [load, attempt]);
  return <section className="panel"><h2>{title}</h2>
    {state.error ? <div role="alert"><p>{state.error.status === 404 ? '找不到这个 ID。' : '加载失败。'} {state.error.code || state.error.message}</p>
      <button onClick={() => setAttempt(n => n + 1)}>重新加载</button></div>
      : state.data ? children(state.data) : <p role="status">正在加载…</p>}
  </section>;
}
