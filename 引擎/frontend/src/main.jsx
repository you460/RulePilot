import React from 'react';
import { createRoot } from 'react-dom/client';
import App from './App.jsx';
import './style.css';

import {loadWorkspace} from './workspaceSettings.js';

const root = createRoot(document.getElementById('root'));
loadWorkspace().then(() => root.render(<App/>)).catch(error => {
  root.render(<main role="alert">工作区读取失败。{error.message} <button onClick={()=>location.reload()}>重新读取</button></main>);
});
