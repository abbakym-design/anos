'use strict';

const test = require('node:test');
const assert = require('node:assert/strict');
const { canvasCommand, createCanvas } = require('../../apps/ai-shell/canvas.cjs');
const { youtubeCommand, youtubeURL, youtubeResults } = require('../../apps/ai-shell/youtube.cjs');

test('converts an explicit YouTube search to the public results URL', () => {
  const operation = youtubeCommand('Открой YouTube и найди северное сияние & космос');
  assert.equal(operation.action, 'search');
  const url = youtubeURL(operation.action, operation.query);
  assert.equal(url.origin, 'https://www.youtube.com');
  assert.equal(url.pathname, '/results');
  assert.equal(url.searchParams.get('search_query'), 'северное сияние & космос');
  assert.equal(youtubeCommand('Открой youtube.com'), undefined);
  assert.deepEqual(youtubeCommand('включи видео 2'), { action: 'open-result', index: 1 });
  assert.throws(() => youtubeURL('watch', '../bad'));
});

test('rejects unknown video IDs and duplicates in extracted titles', () => {
  const clean = youtubeResults([
    { id: 'WWP1Bz_3aYQ', title: '  Aurora\u202e   from orbit ' },
    { id: 'WWP1Bz_3aYQ', title: 'duplicate' },
    { id: 'https://elsewhere.test', title: 'untrusted' },
  ]);
  assert.deepEqual(clean, [{ id: 'WWP1Bz_3aYQ', title: 'Aurora from orbit' }]);
});

test('timeline selection is structured and belongs to the displayed screen', async () => {
  const events = [];
  const canvas = createCanvas(screen => events.push(structuredClone(screen)));
  assert.equal(canvasCommand('Сделай таймлайн фото с чекбоксами'), 'timeline');
  const screenId = canvas.show('timeline', 'Снимки с МКС', ['nile', 'aurora']);
  assert.deepEqual(events[0].items.map(photo => photo.id), ['aurora', 'nile']);
  const wait = canvas.selection(screenId, new AbortController().signal);
  assert.ok(canvas.submit(screenId, ['invalid']).error);
  assert.ok(canvas.submit(screenId + 1, ['aurora']).error);
  canvas.submit(screenId, ['aurora']);
  assert.deepEqual(await wait, { selectedIds: ['aurora'] });
});

test('private form returns completion only and cannot be queried as a photo selection', () => {
  const canvas = createCanvas(() => {});
  const screenId = canvas.show('private', 'Слепой ввод');
  assert.ok(canvas.submit(screenId, []).error);
  assert.throws(() => canvas.selection(screenId, new AbortController().signal));
  assert.deepEqual(canvas.privateComplete(screenId), { complete: true });
  assert.equal(canvas.selected, undefined);
});
