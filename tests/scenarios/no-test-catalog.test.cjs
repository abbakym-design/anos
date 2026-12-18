const assert = require('node:assert/strict');
const fs = require('node:fs');
const path = require('node:path');
const { test } = require('node:test');
const app = path.join(__dirname, '../../apps/ai-shell');

test('the test catalog tab and its UI code are removed', () => {
  const html = fs.readFileSync(path.join(app, 'index.html'), 'utf8');
  const renderer = fs.readFileSync(path.join(app, 'renderer.js'), 'utf8');
  assert.doesNotMatch(html, /id="catalog"|Пробная вкладка/);
  assert.doesNotMatch(renderer, /showCatalog/);
  const main = fs.readFileSync(path.join(app, 'main.cjs'), 'utf8');
  assert.doesNotMatch(main, /showCatalog|Пробная вкладка/);
  assert.equal(fs.existsSync(path.join(app, 'browser.cjs')), false);
});

test('the catalog MCP tools and the catalog fixture are removed', () => {
  const server = fs.readFileSync(path.join(__dirname, '../../services/mcp/browser/server.py'), 'utf8');
  assert.doesNotMatch(server, /^def catalog\(/m);
  assert.doesNotMatch(server, /^def select\(/m);
  assert.equal(fs.existsSync(path.join(__dirname, '../fixtures/catalog.html')), false);
});
