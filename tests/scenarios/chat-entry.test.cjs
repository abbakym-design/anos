'use strict';
const test = require('node:test');
const assert = require('node:assert/strict');
const vm = require('node:vm');
const source = require('node:fs').readFileSync(require('node:path').join(__dirname, '../../apps/ai-shell/renderer.js'), 'utf8');
const tick = () => new Promise(resolve => setImmediate(resolve));

function page(network, provider = Promise.resolve({ model: 'test', mode: 'free' })) {
  const elements = new Map(), frames = [], reports = [];
  function el(id) {
    if (!elements.has(id)) {
      const listeners = {};
      elements.set(id, {
        hidden: false, disabled: false, value: '', setAttribute() {}, replaceChildren() {}, querySelector: el,
        addEventListener(type, cb) { (listeners[type] ??= []).push(cb); },
        async fire(type) { await Promise.all((listeners[type] || []).map(cb => cb())); },
        focus() { return this.fire('focus'); },
        getClientRects() { return [{}]; }
      });
    }
    return elements.get(id);
  }
  let poll;
  vm.runInNewContext(source, {
    document: { querySelector: id => el(id.replace(/^#/, '')), getElementById: el,
      body: { classList: { toggle() {} } } },
    window: { shell: {
      checkNetwork: network, providerStatus: () => provider,
      videoStatus: async () => ({}), connectWifi: async () => ({}),
      onText() {}, onModel() {}, onTabs() {}, onVoiceStatus() {}, showSetup: async () => {},
      usageStatus: async () => ({}),
      updateStatus: async () => ({ activeVersion: 89, candidateVersion: null, lastCheck: { status: "current", version: 89 } }),
      updateCheck: async () => ({}), updateInstall: async () => ({}), updateReboot: async () => ({}),
      loadChat: async () => [], saveChat: async () => {},
      reportStartup: async r => reports.push({...r}),
    }, addEventListener() {}},
    URLSearchParams, Option: class {}, updateCanvasVisibility() {}, updateWorkbenchVisibility() {},
    location:{search:''}, performance, setTimeout, clearTimeout,
    setInterval: cb => { poll = cb; }, requestAnimationFrame: cb => frames.push(cb),
    PerformanceObserver: class {
      constructor(callback) { this.callback = callback; }
      observe() { setImmediate(() => this.callback({getEntries: () => [{name:'first-contentful-paint',startTime:1}]})); }
      disconnect() {}
    },
  });
  return {el, reports, poll, async flush() {
    await tick();
    while (frames.length) frames.shift()();
    await tick();
  }};
}

test('offline boot then Wi-Fi enables the chat once, respecting explicit settings', async () => {
  let ready = false;
  const p = page(async () => ({ready}));
  await p.flush();
  assert.equal(p.el('setup').hidden, false);
  assert.equal(p.el('[type=submit]').disabled, true);
  ready = true;
  p.poll();
  await p.flush();
  assert.equal(p.el('setup').hidden, true);
  assert.equal(p.el('[type=submit]').disabled, false);
  await p.el('settings').fire('click');
  await p.flush();
  assert.equal(p.el('setup').hidden, false);
  assert.deepEqual(p.reports.filter(r=>r.kind === 'chat-ready'), [{kind:'chat-ready',automatic:true}]);
});

test('a late successful probe cannot hide a credential editor', async () => {
  for (const id of ['subscription','provider-key','wifi-password','provider']) {
    const p = page(async () => ({ready:true}));
    p.el(id).focus();
    await p.flush();
    assert.equal(p.el('setup').hidden, false);
    await p.el('close-setup').fire('click');
    await p.flush();
    assert.deepEqual(p.reports.filter(r=>r.kind === 'chat-ready'), [{kind:'chat-ready',automatic:false}]);
  }
});

test('successful Wi-Fi join from first setup opens chat without a second click', async () => {
  let ready = false;
  const p = page(async () => ({ready}));
  await p.flush();
  p.el('wifi-password').focus();
  ready = true;
  await p.el('join').fire('click');
  await p.flush();
  assert.equal(p.el('form').hidden, false);
  assert.deepEqual(p.reports.filter(r=>r.kind === 'chat-ready'), [{kind:'chat-ready',automatic:true}]);
});

test('offline chat screen reports local ui-ready without a gateway probe', async () => {
  const p = page(async () => ({ready:false}));
  await p.flush();
  await p.el('close-setup').fire('click');
  await p.flush();
  assert.deepEqual(p.reports.filter(r=>r.kind), [{kind:'ui-ready', automatic:false}]);
  assert.equal(p.el('setup').hidden, true);
  assert.equal(p.el('[type=submit]').disabled, true);
});

test('online boot waits for provider status and never submits a request', async () => {
  let release;
  const p = page(async () => ({ready:true}), new Promise(resolve=>{ release=resolve; }));
  await p.flush();
  assert.equal(p.el('setup').hidden, false);
  release({model:'test',mode:'free',persistent:true});
  await p.flush();
  assert.equal(p.el('save-provider').textContent, 'Сохранить в Сейфе');
  assert.equal(p.el('setup').hidden, true);
  assert.equal(p.el('[type=submit]').disabled, false);
});
