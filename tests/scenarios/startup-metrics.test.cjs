const { test } = require('node:test');
const assert = require('node:assert/strict');
const { mkdtempSync, readFileSync, rmSync, existsSync } = require('node:fs');
const { tmpdir } = require('node:os');
const { join } = require('node:path');
const { createStartupMetrics } = require('../../apps/ai-shell/startup-metrics.cjs');

test('maps renderer times to kernel uptime and keeps only the first valid sample', t => {
  const dir = mkdtempSync(join(tmpdir(), 'anos-startup-'));
  t.after(() => rmSync(dir, { recursive: true, force: true }));
  let boot = 120;
  const record = createStartupMetrics(dir, () => boot);
  boot = 123.4;
  const sample = { rendererNowMs: 2340, inputReadyMs: 2200, firstContentfulPaintMs: 1000, chatEnabled: false };
  assert.equal(record(sample), true);
  const saved = JSON.parse(readFileSync(join(dir, 'startup-metrics.json')));
  assert.equal(saved.firstContentfulPaintBootSeconds, 122.06);
  assert.equal(saved.inputReadyBootSeconds, 123.26);
  assert.equal(saved.chatEnabled, false);
  assert.equal(record({ ...sample, chatEnabled: true }), false);
});

test('rejects invalid clock samples without writing a report', t => {
  const dir = mkdtempSync(join(tmpdir(), 'anos-startup-'));
  t.after(() => rmSync(dir, { recursive: true, force: true }));
  const record = createStartupMetrics(dir, () => 10);
  for (const sample of [null, { rendererNowMs: NaN }, { rendererNowMs: 2, inputReadyMs: 3, firstContentfulPaintMs: 1, chatEnabled: false }, { rendererNowMs: 20, inputReadyMs: 10, firstContentfulPaintMs: 21, chatEnabled: false }]) assert.equal(record(sample), false);
  assert.equal(existsSync(join(dir, 'startup-metrics.json')), false);
});

test('chat readiness is independent of first paint and excludes extra fields', t => {
  const dir = mkdtempSync(join(tmpdir(), 'anos-chat-'));
  t.after(() => rmSync(dir, { recursive: true, force: true }));
  let clock = 11;
  const record = createStartupMetrics(dir, () => clock);
  assert.equal(record({ kind: 'chat-ready', automatic: 1 }), false);
  clock = 15;
  assert.equal(record({ kind: 'chat-ready', automatic: true, extra: 'ignored' }), true);
  clock = 16;
  assert.equal(record({ kind: 'chat-ready', automatic: false }), false);
  assert.equal(record({ rendererNowMs: 200, inputReadyMs: 100, firstContentfulPaintMs: 120, chatEnabled: true }), true);
  const saved = JSON.parse(readFileSync(join(dir, 'chat-ready.json')));
  assert.equal(saved.chatReadyBootSeconds, 15);
  assert.equal(saved.automatic, true);
  assert.equal(saved.extra, undefined);
});

test('ui-ready is a separate local readiness signal', t => {
  const dir = mkdtempSync(join(tmpdir(), 'anos-ui-ready-'));
  t.after(() => rmSync(dir, { recursive: true, force: true }));
  let clock = 11;
  const record = createStartupMetrics(dir, () => clock);
  assert.equal(record({ kind: 'ui-ready', automatic: true }), true);
  assert.equal(record({ kind: 'ui-ready', automatic: false }), false);
  clock = 13;
  assert.equal(record({ kind: 'chat-ready', automatic: true }), true);
  const ui = JSON.parse(readFileSync(join(dir, 'ui-ready.json')));
  assert.equal(ui.uiReadyBootSeconds, 11);
  assert.equal(ui.automatic, true);
  assert.equal(JSON.parse(readFileSync(join(dir, 'chat-ready.json'))).chatReadyBootSeconds, 13);
});
