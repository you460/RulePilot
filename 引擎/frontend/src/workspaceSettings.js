import {API_BASE_URL} from './api.js';

const endpoint = API_BASE_URL + '/workspace-settings';
const legacyKeys = {
  rules: 'rulepilot.active-advanced-rules.v1',
  plugins: 'rulepilot.plugin-choices.v1',
  'last-build': 'rulepilot.singleBuild.request',
};
let state = {};

function legacyStorage(key) {
  return key === 'last-build' ? window.sessionStorage : window.localStorage;
}

export function currentSetting(key) {
  if (!import.meta.env?.PROD) return legacyStorage(key).getItem(legacyKeys[key]);
  return state[key]?.value ?? null;
}

export async function saveSetting(key, value) {
  if (!import.meta.env?.PROD) {
    legacyStorage(key).setItem(legacyKeys[key], value);
    return;
  }
  const response = await fetch(endpoint + '/' + key, {
    method:'PUT', headers:{'Content-Type':'application/json'},
    body:JSON.stringify({revision:state[key]?.revision ?? 0, value}),
  });
  if (!response.ok) throw Error(response.status === 409
    ? '其他窗口已更新设置，请刷新后重试。' : '保存失败，请检查工作台运行目录是否可写。');
  const {revision} = await response.json();
  state[key] = {revision,value};
}

export async function loadWorkspace() {
  if (!import.meta.env?.PROD) return;
  const response = await fetch(endpoint,{cache:'no-store'});
  if (!response.ok) throw Error('无法读取工作区设置，请检查服务后刷新。');
  state = await response.json();
  for (const key of Object.keys(legacyKeys)) {
    if (state[key]) continue;
    let legacy;
    try { legacy = legacyStorage(key).getItem(legacyKeys[key]); }
    catch { continue; }
    if (legacy !== null) await saveSetting(key, legacy);
  }
}
