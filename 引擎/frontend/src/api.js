// Transport only. Official task/fact/prediction validation remains on the backend.
export const API_BASE_URL = import.meta.env?.PROD ? '/api' : 'http://127.0.0.1:8000/api';

export class ApiError extends Error {
  constructor(kind, message, { status = null, code = null, outcomeUnknown = false } = {}) {
    super(message);
    this.name = 'ApiError';
    Object.assign(this, { kind, status, code, outcomeUnknown });
  }
}

const object = value => value !== null && typeof value === 'object' && !Array.isArray(value);
function invalid(message) { return new ApiError('client', message); }
function key(value) {
  if (typeof value !== 'string' || !/^[A-Za-z0-9_.:-]{1,128}$/.test(value)) throw invalid('请求键格式无效。');
  return value;
}
function id(value) {
  if (typeof value !== 'string' || !value.trim()) throw invalid('缺少任务或运行 ID。');
  return encodeURIComponent(value);
}
function json(value) {
  try {
    return JSON.stringify(value, (_, item) => {
      if (item === undefined || typeof item === 'function' || typeof item === 'symbol' ||
          (typeof item === 'number' && !Number.isFinite(item))) throw Error();
      return item;
    });
  } catch { throw invalid('请求必须是可序列化的有限 JSON 数据。'); }
}
export function newRequestKey() {
  return key(globalThis.crypto.randomUUID());
}

function validResponse(type, data) {
  if (!object(data)) return false;
  if (type === 'health') return data.status === 'ok' && typeof data.version === 'string' && typeof data.service === 'string';
  if (type === 'list') return Array.isArray(data.items) && data.items.every(x =>
    object(x) && typeof x.audit_id === 'string' && x.input_mode === 'manual');
  if (type === 'audit') return typeof data.audit_id === 'string' && data.input_mode === 'manual' &&
    object(data.task) && object(data.facts);
  return typeof data.run_id === 'string' && typeof data.audit_id === 'string' &&
    data.input_mode === 'manual' && object(data.prediction) && object(data.internal_report) &&
    ((data.execution_status === 'completed' && ['pass', 'reject', 'ambiguous'].includes(data.label)) ||
     (data.execution_status === 'error' && data.label === null));
}

export function createApi({ fetchImpl = (...args) => globalThis.fetch(...args),
                            makeKey = newRequestKey } = {}) {
  async function request(method, path, type, body, { signal, timeoutMs = 30000 } = {}) {
    if (!Number.isFinite(timeoutMs) || timeoutMs <= 0) throw invalid('超时时间必须为正数。');
    const controller = new AbortController();
    const uncertain = method === 'POST';
    let timer;
    let onAbort;
    const stopped = new Promise((_, reject) => {
      const stop = kind => {
        reject(new ApiError(kind, kind === 'timeout'
          ? '等待超时；不代表后端已停止。'
          : '已停止等待；不代表后端已取消或回滚。', { outcomeUnknown: uncertain }));
        controller.abort();
      };
      onAbort = () => stop('aborted');
      if (signal?.aborted) onAbort();
      else {
        signal?.addEventListener('abort', onAbort, { once: true });
        timer = setTimeout(() => stop('timeout'), timeoutMs);
      }
    });
    const operation = async () => {
      if (controller.signal.aborted) return; // Pre-aborted caller must never send.
      const response = await fetchImpl(API_BASE_URL + path, {
        method, signal: controller.signal, credentials: 'omit', redirect: 'error',
        headers: body === undefined ? { Accept: 'application/json' } :
          { Accept: 'application/json', 'Content-Type': 'application/json' },
        ...(body === undefined ? {} : { body }),
      });
      const text = await response.text();
      let data;
      try { data = JSON.parse(text); }
      catch {
        if (response.ok) throw new ApiError('invalid_json', '服务返回了无效 JSON。', {
          status: response.status, outcomeUnknown: uncertain });
      }
      if (!response.ok) {
        const code = typeof data?.error?.code === 'string' ? data.error.code : null;
        throw new ApiError('http', '请求失败，请检查错误代码后再操作。', {
          status: response.status, code,
          outcomeUnknown: uncertain && response.status >= 500 });
      }
      if (!(method === 'POST' ? [200, 201] : [200]).includes(response.status) || !validResponse(type, data)) {
        throw new ApiError('invalid_response', '服务响应结构不符合预期。', {
          status: response.status, outcomeUnknown: uncertain });
      }
      return data;
    };
    try { return await Promise.race([stopped, operation()]); }
    catch (error) {
      if (error instanceof ApiError) throw error;
      throw new ApiError('network', '未能取得服务响应。', { outcomeUnknown: uncertain });
    } finally {
      clearTimeout(timer);
      signal?.removeEventListener('abort', onAbort);
    }
  }

  // Each handle owns one logical submission and immutable serialized payload.
  // Keep it across retries. Deliberately call prepareRun again only for a NEW run.
  // Handles live in memory only; there is no automatic retry or server cancellation.
  function submission(path, type, payload) {
    const requestKey = key(makeKey());
    const body = json({ ...payload, request_key: requestKey });
    return Object.freeze({
      requestKey,
      submit: options => request('POST', path, type, body, options),
    });
  }
  return Object.freeze({
    health: options => request('GET', '/health', 'health', undefined, { timeoutMs: 8000, ...options }),
    listAudits: ({ limit = 50, offset = 0 } = {}, options) => {
      if (!Number.isInteger(limit) || limit < 1 || limit > 100 || !Number.isInteger(offset) || offset < 0) {
        throw invalid('分页参数无效。');
      }
      return request('GET', '/audits?limit=' + limit + '&offset=' + offset, 'list', undefined, options);
    },
    getAudit: (auditId, options) => request('GET', '/audits/' + id(auditId), 'audit', undefined, options),
    getRun: (runId, options) => request('GET', '/runs/' + id(runId), 'run', undefined, options),
    createAudit: (payload, options) => {
      key(payload?.request_key);
      return request('POST', '/audits', 'audit', json(payload), options);
    },
    createRun: (auditId, payload, options) => {
      key(payload?.request_key);
      return request('POST', '/audits/' + id(auditId) + '/runs', 'run', json(payload), options);
    },
    prepareAudit: payload => {
      if (!object(payload) || !object(payload.task) || !object(payload.facts) ||
          Object.keys(payload).some(k => !['task', 'facts', 'input_mode'].includes(k)) ||
          (payload.input_mode !== undefined && payload.input_mode !== 'manual')) {
        throw invalid('人工任务提交必须包含 task、facts，且模式只能为 manual。');
      }
      return submission('/audits', 'audit', { ...payload, input_mode: 'manual' });
    },
    prepareRun: auditId => submission('/audits/' + id(auditId) + '/runs', 'run', {}),
  });
}

export const api = createApi();
