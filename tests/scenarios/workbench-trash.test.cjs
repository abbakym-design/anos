'use strict';

const assert = require('node:assert/strict');
const { EventEmitter } = require('node:events');
const fs = require('node:fs');
const { createRequire } = require('node:module');
const { tmpdir } = require('node:os');
const { join, resolve } = require('node:path');
const { PassThrough, Writable } = require('node:stream');
const test = require('node:test');
const vm = require('node:vm');
const { createActionGate } = require('../../apps/ai-shell/action-gate.cjs');

const filename = resolve(__dirname, '../../apps/ai-shell/workbench.cjs');
const localRequire = createRequire(filename);

function openWorkbench(runtime) {
  const module = { exports: {} };
  const operations = [];
  function spawn() {
    const child = new EventEmitter();
    child.stdout = new PassThrough();
    let input = '';
    child.stdin = new Writable({
      write(chunk, _encoding, done) { input += chunk.toString(); done(); },
    });
    child.stdin.on('finish', () => {
      const request = JSON.parse(input);
      operations.push(request);
      const response = request.operation === 'list' ? { entries: [
        { name: 'one.jpg', kind: 'photos', bytes: 42, etag: '"one"' },
        { name: 'two.jpg', kind: 'photos', bytes: 43, etag: '"two"' },
      ] } : { moved: request.files.map(file => file.name), failure: null };
      setImmediate(() => {
        child.stdout.end(JSON.stringify(response));
        child.emit('close', 0);
      });
    });
    return child;
  }
  vm.runInNewContext(fs.readFileSync(filename, 'utf8'), {
    AbortController, AbortSignal, URL, setTimeout, clearTimeout, module,
    process: { platform: 'linux', env: {} },
    require(name) {
      if (name === 'node:child_process') return { spawn };
      if (name === 'node:fs') return {
        ...fs,
        statfsSync: () => ({ type: 0x01021994 }),
        readFileSync: (path, ...args) => path === '/proc/swaps' ? 'Filename\n' : fs.readFileSync(path, ...args),
      };
      return localRequire(name);
    },
  }, { filename });
  return { workbench: module.exports.createWorkbench('/unused', runtime, () => {}),
    command: module.exports.workbenchCommand, operations };
}

test('the gate binds file versions and destination before a single WebDAV trash request', async () => {
  const runtime = fs.mkdtempSync(join(tmpdir(), 'anos-trash-gate-'));
  const { workbench, command, operations } = openWorkbench(runtime);
  let card;
  const gate = createActionGate({ changed: value => { card = value; }, journal() {} });
  const issue = () => {
    gate.issue({
      payload: workbench.trashBinding(),
      card: { title: 'Перемещение в корзину WebDAV' },
      readCurrent: workbench.trashBinding,
      execute: workbench.moveToTrash,
    });
    return card.token;
  };
  try {
    await workbench.connect('https://example.test/files/', '', '');
    const [one, two] = workbench.snapshot().entries;
    workbench.select([one.id]);
    assert.equal(workbench.trashBinding().destination, 'example.test/files/.anos-trash/');
    const rejected = issue();
    gate.reject(rejected);
    assert.ok((await gate.confirm(rejected)).error);

    const stale = issue();
    workbench.select([two.id]);
    assert.ok((await gate.confirm(stale)).error);
    assert.deepEqual(operations.map(entry => entry.operation), ['list']);

    assert.equal(command('Удали все фото в облаке'), 'trash-photos');
    assert.equal(command('Удали все файлы в облаке'), undefined);
    await workbench.refreshFiles();
    assert.equal(workbench.selectPhotosForTrash(), undefined);
    const approved = issue();
    assert.equal((await gate.confirm(approved)).moved, 2);
    assert.ok((await gate.confirm(approved)).error);
    assert.deepEqual(operations.map(entry => entry.operation), ['list', 'list', 'trash']);
    assert.deepEqual(operations[2].files, [
      { name: 'one.jpg', etag: '"one"', bytes: 42 }, { name: 'two.jpg', etag: '"two"', bytes: 43 },
    ]);
  } finally {
    gate.cancel();
    workbench.dispose();
    fs.rmSync(runtime, { recursive: true, force: true });
  }
});
