'use strict';

const assert = require('node:assert/strict');
const { test } = require('node:test');
const { fallbackFor, modelCommand, modelFor, selectModel } = require('../../apps/ai-shell/provider.cjs');
const { createOpenCodeOutput } = require('../../apps/ai-shell/opencode-output.cjs');
const { createSessionUsage } = require('../../apps/ai-shell/session-usage.cjs');

test('only allowlisted models are selected and a reserve cannot use a paid key', () => {
  const primary = modelFor();
  const reserve = modelCommand('/model hy4-flash-free');
  const paid = modelFor('fake-key');
  assert.equal(modelCommand('модель'), '');
  assert.equal(modelCommand('Какую модель поддерживает приложение?'), undefined);
  assert.equal(fallbackFor(primary, reserve), reserve);
  assert.equal(fallbackFor(primary, primary), undefined);
  assert.equal(fallbackFor(primary, paid), undefined);
  assert.equal(selectModel(paid, false), undefined);
  assert.equal(selectModel(paid, true).id, paid);
  assert.equal(selectModel(modelCommand('/model custom/unknown'), true), undefined);
});

test('session totals preserve recorded usage when an attempt lacks billing data', () => {
  const tracker = createSessionUsage();
  const parser = createOpenCodeOutput();
  const step = { type: 'step_finish', part: { id: 'step', cost: 0.0007, tokens: { input: 100, output: 10 } } };
  parser.push(JSON.stringify(step));
  assert.equal(tracker.setLimit(0.0005), true);
  tracker.add(createOpenCodeOutput().finish().usage, false);
  tracker.add(parser.finish().usage, true);
  const state = tracker.snapshot();
  assert.equal(state.requests, 2);
  assert.equal(state.pricedRequests, 1);
  assert.equal(state.partialCost, 1);
  assert.equal(state.partialTokens, 1);
  assert.equal(state.costUSD, 0.0007);
  assert.equal(state.input, 100);
  assert.equal(state.output, 10);
  assert.equal(state.limitReached, true);
  assert.equal(tracker.setLimit(-1), false);
  assert.equal(tracker.setLimit(null), true);
  assert.equal(tracker.snapshot().limitReached, false);
});
