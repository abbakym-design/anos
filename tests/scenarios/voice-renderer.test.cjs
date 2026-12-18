'use strict';
const test = require('node:test');
const assert = require('node:assert/strict');
const vm = require('node:vm');
const { readFileSync } = require('node:fs');
const source = readFileSync(require('node:path').join(__dirname, '../../lab/voice-check-renderer.js'), 'utf8');

function renderer(record) {
  const elements = new Map(), acknowledgements = [];
  const element = id => {
    if (!elements.has(id)) elements.set(id, { value: id === 'language' ? 'auto' : '', textContent: '', disabled: false, classList: { toggle() {}, remove() {} } });
    return elements.get(id);
  };
  let onStatus;
  vm.runInNewContext(source, {
    document: { getElementById: element, addEventListener() {} },
    window: { voice: {
      onStatus: cb => { onStatus = cb; }, record,
      acknowledge: async data => { acknowledgements.push({ ...data }); return true; },
      cancel() {}, rate: async () => true, finish() {},
    } },
    requestAnimationFrame: cb => setImmediate(cb),
    setTimeout: (cb, ms) => { const timer = setTimeout(cb, ms); timer.unref(); return timer; },
  });
  onStatus({ modules: 'Ready', ready: true });
  return { element, onStatus, acknowledgements };
}

test('a late recognition result replaces the previous text and acknowledges assignment after frames', async () => {
  let resolve;
  const page = renderer(() => new Promise(done => { resolve = done; }));
  page.element('text').value = 'Previous result';
  const recording = page.element('record').onclick();
  assert.equal(page.element('text').value, 'Previous result');
  page.onStatus({ memory: 'Memory update while recognition is pending' });
  assert.equal(page.element('record').disabled, true);
  assert.equal(page.element('language').disabled, true);
  resolve({ id: 7, text: 'Open the browser.', detectedLanguage: 'en', status: 'Done' });
  await recording;
  assert.equal(page.element('text').value, 'Open the browser.');
  assert.deepEqual(page.acknowledgements, [{ id: 7, assignedCharacters: 17, animationFramesObserved: true }]);
  assert.equal(page.element('good').disabled, false);
  assert.equal(page.element('record').disabled, false);
  assert.equal(page.element('language').disabled, false);
});

test('an empty subsequent result preserves the previous text and clearly reports failure', async () => {
  const page = renderer(async () => ({ id: 2, text: '', status: 'No speech' }));
  page.element('text').value = 'Already recognized';
  await page.element('record').onclick();
  assert.equal(page.element('text').value, 'Already recognized');
  assert.match(page.element('result-state').textContent, /предыдущий текст/);
  assert.equal(page.element('good').disabled, true);
  assert.equal(page.acknowledgements.length, 0);
});

test('a failed first request gives an explicit error and allows retry without an acknowledgement', async () => {
  const page = renderer(async () => { throw new Error('IPC failed'); });
  await page.element('record').onclick();
  assert.equal(page.element('text').value, '');
  assert.match(page.element('result-state').textContent, /не получена/);
  assert.equal(page.element('record').disabled, false);
  assert.equal(page.acknowledgements.length, 0);
});
