'use strict';

const assert = require('node:assert/strict');
const fs = require('node:fs');
const { createRequire } = require('node:module');
const { tmpdir } = require('node:os');
const { resolve, join } = require('node:path');
const test = require('node:test');
const vm = require('node:vm');

const filename = resolve(__dirname, '../../apps/ai-shell/workbench.cjs');
const fixture = resolve(__dirname, '../fixtures/untrusted-invoice.pdf');

function workbenchPage() {
  const elements = new Map();
  const element = () => ({
    value: '', hidden: false,
    addEventListener() {},
    append(...children) { this.children = children; },
    replaceChildren(...children) { this.children = children; },
    querySelector() { return element(); },
  });
  let render;
  const lookup = id => {
    if (!elements.has(id)) elements.set(id, element());
    return elements.get(id);
  };
  vm.runInNewContext(fs.readFileSync(resolve(__dirname, '../../apps/ai-shell/workbench-renderer.js'), 'utf8'), {
    document: { getElementById: lookup, createElement: element },
    window: { shell: { onWorkbench(callback) { render = callback; } } },
  });
  return { render, lookup };
}

test('importing a PDF marks it as untrusted without starting a worker or outbound action', async () => {
  const runtime = fs.mkdtempSync(join(tmpdir(), 'anos-untrusted-pdf-'));
  const bytes = fs.readFileSync(fixture);
  const localRequire = createRequire(filename);
  const module = { exports: {} };
  vm.runInNewContext(fs.readFileSync(filename, 'utf8'), {
    AbortController, setTimeout, clearTimeout, module,
    process: { platform: 'linux' },
    require(name) {
      if (name === 'node:child_process') return { spawn() { assert.fail('Import is local byte copying'); } };
      if (name === 'node:fs') return {
        ...fs,
        statfsSync: () => ({ type: 0x01021994 }),
        readFileSync: (path, ...args) => path === '/proc/swaps' ? 'Filename\n' : fs.readFileSync(path, ...args),
      };
      return localRequire(name);
    },
  }, { filename });

  const workbench = module.exports.createWorkbench('/unused', runtime, () => {});
  try {
    await workbench.stageExternal('usb', async () => ({ bytes, extension: '.pdf', label: 'Учебный счёт' }));
    const snapshot = workbench.snapshot();
    const result = snapshot.result;
    assert.equal(result.untrustedDocument, true);
    assert.equal(result.extension, '.pdf');
    assert.equal(result.size, bytes.length);
    assert.equal(workbench.trashBinding(), null);
    assert.equal(workbench.publishBinding(result.name), null);
    assert.deepEqual(workbench.printBytes(result.sha256), bytes);
    assert.doesNotMatch(JSON.stringify(snapshot), /FIXTURE_ONLY/);

    const page = workbenchPage();
    page.render(snapshot);
    assert.equal(page.lookup('wb-pdf-note').hidden, false);
    workbench.discard();
    page.render(workbench.snapshot());
    assert.equal(page.lookup('wb-pdf-note').hidden, true);
  } finally {
    workbench.dispose();
    fs.rmSync(runtime, { recursive: true, force: true });
  }
});
