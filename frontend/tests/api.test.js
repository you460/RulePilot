import test from 'node:test';
import assert from 'node:assert/strict';
import { API_BASE_URL, ApiError, createApi, newRequestKey } from '../src/api.js';

// A missing mock must fail rather than contact any service.
globalThis.fetch = () => { throw new Error('Real fetch is forbidden in tests'); };
const health = { status: 'ok', service: 'RulePilot API', version: '0.1.0' };
const audit = { audit_id: 'a1', input_mode: 'manual', task: {}, facts: {} };
const run = { run_id: 'r1', audit_id: 'a1', input_mode: 'manual', execution_status: 'completed',
  label: 'pass', prediction: {}, internal_report: {} };
const response = (data, status = 200) => new Response(JSON.stringify(data), { status });
const match = (kind, status = null) => error =>
  error instanceof ApiError && error.kind === kind && error.status === status;

test('health GET uses fixed base and no request body', async () => {
  const api = createApi({ fetchImpl: async (url, options) => {
    assert.equal(url, API_BASE_URL + '/health');
    assert.equal(options.method, 'GET');
    assert.equal(options.credentials, 'omit');
    assert.equal(options.redirect, 'error');
    assert.equal(options.body, undefined);
    return response(health);
  } });
  assert.deepEqual(await api.health(), health);
});
for (const status of [200, 201]) {
  test('POST serialization and response ' + status, async () => {
    const body = { request_key: 'stable-1', input_mode: 'manual', task: { name: '中文' }, facts: {} };
    const api = createApi({ fetchImpl: async (_, options) => {
      assert.equal(options.method, 'POST');
      assert.equal(options.headers['Content-Type'], 'application/json');
      assert.deepEqual(JSON.parse(options.body), body);
      return response(audit, status);
    } });
    assert.deepEqual(await api.createAudit(body), audit);
  });
}
test('all query and run routes preserve endpoint contracts', async () => {
  const seen = [];
  const api = createApi({ fetchImpl: async (url, options) => {
    seen.push([url, options.method, options.body]);
    return response(url.includes('?') ? { items: [] } : url.endsWith('/runs') ||
      url.includes('/runs/') ? run : audit);
  } });
  assert.deepEqual(await api.listAudits({ limit: 10, offset: 20 }), { items: [] });
  await api.getAudit('a space');
  await api.getRun('r1');
  await api.createRun('a1', { request_key: 'r-key' });
  assert.deepEqual(seen.map(x => x.slice(0, 2)), [
    [API_BASE_URL + '/audits?limit=10&offset=20', 'GET'],
    [API_BASE_URL + '/audits/a%20space', 'GET'],
    [API_BASE_URL + '/runs/r1', 'GET'],
    [API_BASE_URL + '/audits/a1/runs', 'POST'],
  ]);
  assert.deepEqual(JSON.parse(seen[3][2]), { request_key: 'r-key' });
});
for (const [status, code] of [[404,'audit_not_found'],[409,'idempotency_key_conflict'],
  [413,'request_too_large'],[422,'invalid_request'],[500,'internal_execution_error'],[503,'storage_unavailable']]) {
  test('HTTP ' + status + ' remains an HTTP error', async () => {
    const api = createApi({ fetchImpl: async () => response({ error: { code, message: 'server detail' } }, status) });
    await assert.rejects(api.createRun('a1', { request_key: 'r-key' }), error => {
      assert.ok(match('http', status)(error));
      assert.equal(error.code, code);
      assert.equal(error.outcomeUnknown, status >= 500);
      return true;
    });
  });
}
test('execution error is a real run, not HTTP failure or ambiguous', async () => {
  const data = { ...run, execution_status: 'error', label: null,
    prediction: { execution_status: 'error', label: null, error_code: 'rule_execution_error' } };
  const api = createApi({ fetchImpl: async () => response(data, 201) });
  assert.deepEqual(await api.createRun('a1', { request_key: 'r-key' }), data);
});
test('invalid JSON on successful POST has unknown outcome', async () => {
  const api = createApi({ fetchImpl: async () => new Response('{', { status: 201 }) });
  await assert.rejects(api.createRun('a1', { request_key: 'r-key' }), error =>
    match('invalid_json', 201)(error) && error.outcomeUnknown);
});
test('non-JSON HTTP failure preserves status', async () => {
  const api = createApi({ fetchImpl: async () => new Response('not JSON', { status: 503 }) });
  await assert.rejects(api.health(), match('http', 503));
});
test('invalid success shape never becomes a business result', async () => {
  const api = createApi({ fetchImpl: async () => response({ execution_status: 'error', label: 'ambiguous' }) });
  await assert.rejects(api.getRun('r1'), match('invalid_response', 200));
});
test('network failure exposes no raw exception or retry', async () => {
  let count = 0;
  const api = createApi({ fetchImpl: async () => { count++; throw new Error('private transport detail'); } });
  await assert.rejects(api.createRun('a1', { request_key: 'r-key' }), error =>
    match('network')(error) && error.outcomeUnknown && !error.message.includes('private'));
  assert.equal(count, 1);
});
test('timeout aborts waiting even when mock fetch ignores signal', async () => {
  let signal;
  const api = createApi({ fetchImpl: (_, opts) => { signal = opts.signal; return new Promise(() => {}); } });
  await assert.rejects(api.createRun('a1', { request_key: 'r-key' }, { timeoutMs: 5 }), error =>
    match('timeout')(error) && error.outcomeUnknown);
  assert.equal(signal.aborted, true);
});
test('timeout also bounds response-body waiting', async () => {
  const api = createApi({ fetchImpl: async () => ({ ok: true, status: 200, text: () => new Promise(() => {}) }) });
  await assert.rejects(api.health({ timeoutMs: 5 }), match('timeout'));
});
test('caller abort means stopped waiting, not server cancellation', async () => {
  const controller = new AbortController();
  const api = createApi({ fetchImpl: async () => new Promise(() => {}) });
  const pending = api.createRun('a1', { request_key: 'r-key' }, { signal: controller.signal });
  controller.abort();
  await assert.rejects(pending, error => match('aborted')(error) && error.outcomeUnknown &&
    error.message.includes('不代表后端已取消或回滚'));
});
test('pre-aborted request is never sent', async () => {
  let calls = 0;
  const controller = new AbortController(); controller.abort();
  const api = createApi({ fetchImpl: async () => { calls++; return response(health); } });
  await assert.rejects(api.health({ signal: controller.signal }), match('aborted'));
  assert.equal(calls, 0);
});
test('audit handle snapshots payload and retains key after network failure', async () => {
  const sent = []; let keys = 0;
  const api = createApi({ makeKey: () => 'key-' + ++keys, fetchImpl: async (_, options) => {
    sent.push(options.body);
    if (sent.length === 1) throw new Error('lost response');
    return response(audit);
  } });
  const data = { task: { model: 'ORIGINAL' }, facts: {} };
  const submission = api.prepareAudit(data);
  data.task.model = 'CHANGED';
  await assert.rejects(submission.submit(), match('network'));
  await submission.submit();
  assert.equal(keys, 1);
  assert.equal(submission.requestKey, 'key-1');
  assert.equal(sent[0], sent[1]);
  assert.equal(JSON.parse(sent[1]).task.model, 'ORIGINAL');
  assert.equal(JSON.parse(sent[1]).input_mode, 'manual');
  assert.ok(Object.isFrozen(submission));
});
test('timeout retry retains run key; explicit new run gets a new key', async () => {
  let keys = 0; const sent = [];
  const api = createApi({ makeKey: () => 'run-' + ++keys, fetchImpl: async (_, options) => {
    sent.push(JSON.parse(options.body).request_key);
    if (sent.length === 1) return new Promise(() => {});
    return response(run);
  } });
  const first = api.prepareRun('a1');
  await assert.rejects(first.submit({ timeoutMs: 5 }), match('timeout'));
  await first.submit();
  const deliberateNewRun = api.prepareRun('a1');
  await deliberateNewRun.submit();
  assert.deepEqual(sent, ['run-1', 'run-1', 'run-2']);
});
test('keys are explicit and valid; invalid requests never send', () => {
  const api = createApi({ fetchImpl: () => { throw new Error('must not send'); } });
  assert.match(newRequestKey(), /^[A-Za-z0-9_.:-]{1,128}$/);
  assert.throws(() => api.createRun('a1', {}), match('client'));
  assert.throws(() => api.createAudit({ request_key: 'bad key' }), match('client'));
  assert.throws(() => api.prepareAudit({ task: {}, facts: {}, input_mode: 'vision' }), match('client'));
  assert.throws(() => api.prepareAudit({ task: {}, facts: {}, request_key: 'override' }), match('client'));
  assert.throws(() => api.prepareAudit({ task: {}, facts: { size: NaN } }), match('client'));
  assert.throws(() => api.listAudits({ limit: 101 }), match('client'));
});
test('completed request removes timeout and abort listeners', async () => {
  const c = new AbortController(); let removed = 0;
  const original = c.signal.removeEventListener.bind(c.signal);
  c.signal.removeEventListener = (...args) => { removed++; return original(...args); };
  const api = createApi({ fetchImpl: async () => response(health) });
  await api.health({ signal: c.signal, timeoutMs: 10 });
  c.abort();
  assert.equal(removed, 1);
});
