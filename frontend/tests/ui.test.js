import test from 'node:test';
import assert from 'node:assert/strict';
import { readFileSync, readdirSync } from 'node:fs';
import { fileURLToPath } from 'node:url';
import { registerHooks } from 'node:module';
import { parseSync, transformSync } from 'rolldown/utils';
import React from 'react';
import { renderToStaticMarkup } from 'react-dom/server';

// In-memory JSX loading only: no Vite server, bundling, files or network.
globalThis.fetch = () => { throw new Error('Real fetch is forbidden in tests'); };
registerHooks({
  load(url, context, nextLoad) {
    if (url.startsWith('file:') && url.endsWith('.jsx')) {
      const path = fileURLToPath(url);
      const transformed = transformSync(path, readFileSync(path, 'utf8'), {
        lang: 'jsx', jsx: { runtime: 'classic' },
      });
      assert.deepEqual(transformed.errors, []);
      return { format: 'module', source: transformed.code, shortCircuit: true };
    }
    return nextLoad(url, context);
  },
});
const { default: App } = await import('../src/App.jsx');

test('all source JS and JSX parse without writing generated code', () => {
  const root = new URL('../src/', import.meta.url);
  for (const name of readdirSync(root, { recursive: true }).filter(x => /\.(jsx|js)$/.test(x))) {
    const path = fileURLToPath(new URL(name.replaceAll('\\', '/'), root));
    assert.deepEqual(parseSync(path, readFileSync(path, 'utf8')).errors, [], name);
  }
});
for (const [hash, title, detail] of [
  ['#/audits', '人工事实审核工作台', '没有加载历史任务数据'],
  ['#/audits/new', '新建审核任务', '尚未创建服务端任务'],
  ['#/audits/a1', '审核任务详情', 'a1'],
  ['#/runs/r1', '运行结果', 'r1'],
  ['#/unknown', '页面地址无效', '没有发起业务请求'],
]) {
  test('offline page rendering: ' + hash, () => {
    globalThis.window = { location: { hash } };
    const html = renderToStaticMarkup(React.createElement(App));
    assert.ok(html.includes(title));
    assert.ok(html.includes(detail));
    assert.ok(html.includes('人工事实输入'));
    assert.ok(html.includes('正在连接后端'));
    assert.ok(html.includes('aria-live="polite"'));
    assert.ok(!html.includes('<img'));
    delete globalThis.window;
  });
}
test('run ID is escaped text, never injected HTML', () => {
  globalThis.window = { location: { hash: '#/runs/%3Cscript%3E' } };
  const html = renderToStaticMarkup(React.createElement(App));
  assert.ok(html.includes('&lt;script&gt;'));
  assert.ok(!html.includes('<script>'));
  delete globalThis.window;
});
