import test from 'node:test';
import assert from 'node:assert/strict';
import { parseHash, routeFor } from '../src/navigation.js';
for (const [hash, expected] of [
  ['', { page: 'home' }], ['#/audits', { page: 'home' }],
  ['#/audits/new', { page: 'new' }], ['#/audits/a1', { page: 'audit', id: 'a1' }],
  ['#/runs/r1', { page: 'run', id: 'r1' }],
  ['#/batches', { page:'batches' }], ['#/releases', { page:'releases' }],
  ['#/batches/4ac553be-dc29-45ff-bd0c-8e7ce04d97fc', {page:'batches', id:'4ac553be-dc29-45ff-bd0c-8e7ce04d97fc'}],
]) {
  test('hash navigation ' + (hash || 'initial'), () => assert.deepEqual(parseHash(hash), expected));
}
for (const hash of ['#/runs/', '#/runs/%ZZ', '#/runs/a/b', '#/runs/%2F', '#/runs/%00', '#/other']) {
  test('invalid route is explicit: ' + hash, () => assert.deepEqual(parseHash(hash), { page: 'not-found' }));
}
test('ID encoding round-trip does not interpret hash/query as navigation', () => {
  const hash = routeFor('run', 'r?#中文');
  assert.deepEqual(parseHash(hash), { page: 'run', id: 'r?#中文' });
});
test('blank or unsafe lookup cannot become a route', () => {
  for (const value of ['', ' ', 'x/y', 'x\\y', 'x\n']) assert.throws(() => routeFor('run', value));
});
