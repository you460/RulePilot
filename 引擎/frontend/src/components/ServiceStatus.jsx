import React, { useEffect, useState } from 'react';
import { api } from '../api.js';
import Icon from './Icon.jsx';

export default function ServiceStatus() {
  const [state, set] = useState(null),
    [attempt, retry] = useState(0),
    [open, toggle] = useState(false);
  useEffect(() => {
    let active = true;
    const controller = new AbortController();
    const check = () =>
      api
        .health({ signal: controller.signal })
        .then((v) => active && set(v))
        .catch(() => active && set(false));
    check();
    const timer = setInterval(check, 30000);
    return () => {
      active = false;
      clearInterval(timer);
      controller.abort();
    };
  }, [attempt]);
  return (
    <div className="connection">
      <span role="status" className={'signal ' + (state ? 'up' : '')}>
        {state ? '服务已连接' : state === null ? '连接中' : '服务未连接'}
      </span>
      <button
        aria-label="连接设置"
        aria-expanded={open}
        onClick={() => toggle(!open)}
      >
        <Icon name="settings" />
      </button>
      {open && (
        <div className="popover">
          <strong>服务连接</strong>
          <p>
            {state ? state.service + ' · ' + state.version : '尚未取得健康响应'}
          </p>
          <button onClick={() => retry((n) => n + 1)}>重新检测</button>
        </div>
      )}
    </div>
  );
}
