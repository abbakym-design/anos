'use strict';

const assert = require('node:assert/strict');
const { execFile } = require('node:child_process');
const { once } = require('node:events');
const { mkdtempSync, readFileSync, rmSync } = require('node:fs');
const { createServer } = require('node:net');
const { tmpdir } = require('node:os');
const { join } = require('node:path');
const { test } = require('node:test');
const { promisify } = require('node:util');
const vm = require('node:vm');
const { createCanvas } = require('../../apps/ai-shell/canvas.cjs');

const run = promisify(execFile);
const root = join(__dirname, '../..');
const shellFile = name => readFileSync(join(root, 'apps/ai-shell', name), 'utf8');

class FixtureElement {
  constructor(tagName) {
    this.tagName = tagName;
    this.children = [];
    this.listeners = new Map();
  }
  append(...children) { this.children.push(...children); }
  replaceChildren(...children) { this.children = children; }
  querySelector(tagName) {
    return this.children.find(child => child.tagName === tagName) ||
      this.children.map(child => child.querySelector(tagName)).find(Boolean);
  }
  reset() {
    if (this.tagName === 'input') this.value = '';
    for (const child of this.children) child.reset();
  }
  setAttribute() {}
  addEventListener(event, listener) { this.listeners.set(event, listener); }
  fire(event) { return this.listeners.get(event)({ preventDefault() {} }); }
}

function fixture(directory) {
  const views = new Map();
  const events = new Map();
  const ipc = [];
  let destination = join(directory, 'preview.svg');
  let shell;
  const canvas = createCanvas(screen => events.get('canvas:changed')({}, structuredClone(screen)));
  const handlers = new Map([
    ['canvas:private-complete', id => canvas.privateComplete(id)],
    ['canvas:private-preview', id => canvas.savePrivatePreview(id, async () => destination)],
  ]);
  vm.runInNewContext(shellFile('preload.cjs'), {
    require(moduleName) {
      assert.equal(moduleName, 'electron');
      return {
        contextBridge: { exposeInMainWorld(name, api) { assert.equal(name, 'shell'); shell = api; } },
        ipcRenderer: {
          on(channel, listener) { events.set(channel, listener); },
          async invoke(channel, ...args) {
            ipc.push([channel, ...args]);
            assert.ok(handlers.has(channel));
            return handlers.get(channel)(...args);
          },
        },
      };
    },
  });
  vm.runInNewContext(shellFile('canvas-renderer.js'), {
    document: {
      querySelector(selector) {
        if (!views.has(selector)) views.set(selector, new FixtureElement('section'));
        return views.get(selector);
      },
      createElement: tagName => new FixtureElement(tagName),
    },
    window: { shell },
  });
  return {
    canvas, ipc, shell, content: views.get('#canvas-content'),
    selectPath(file) { destination = file; },
  };
}

async function mcpStatus(socketPath) {
  // Exercise the shipped Python adapter. The registration fixture avoids needing
  // FastMCP installed on the development host. I/O still uses the real Unix socket.
  const driver = `
import __future__
import pathlib
import sys
from types import SimpleNamespace

class Registration:
    def __init__(self, _name):
        pass

    def tool(self):
        return lambda function: function

sys.modules["mcp.server.fastmcp"] = SimpleNamespace(FastMCP=Registration)
source = pathlib.Path(sys.argv[1])
tools = {"__name__": "canvas_adapter"}
exec(compile(source.read_bytes(), str(source), "exec", flags=__future__.annotations.compiler_flag), tools)
print(tools["private_form_status"]())
`;
  const serverPath = join(root, 'services/mcp/canvas/server.py');
  const { stdout } = await run('python3', ['-c', driver, serverPath], {
    env: { ...process.env, ANOS_CANVAS_SOCKET: socketPath },
  });
  return JSON.parse(stdout);
}

test('blind input exposes only completion status to MCP and exports a form preview without entered values', async t => {
  const directory = mkdtempSync(join(tmpdir(), 'anos-ac6-'));
  const page = fixture(directory);
  const socketPath = join(directory, 'tool.sock');
  const toolRequests = [];
  const socket = createServer(connection => {
    connection.setEncoding('utf8');
    let input = '';
    connection.on('data', chunk => {
      input += chunk;
      if (!input.endsWith('\n')) return;
      const request = JSON.parse(input);
      toolRequests.push(request);
      assert.deepEqual(request, { action: 'canvas-private-status' });
      connection.end(JSON.stringify({ result: page.canvas.privateStatus() }) + '\n');
    });
  }).listen(socketPath);
  t.after(() => {
    socket.close();
    rmSync(directory, { recursive: true, force: true });
  });
  await once(socket, 'listening');

  const id = page.canvas.show('private', 'Слепой ввод');
  const form = page.content.querySelector('form');
  const fields = form.children.filter(field => field.tagName === 'label').map(label => label.querySelector('input'));
  const exportButton = page.content.children.find(child => child.tagName === 'button');
  assert.equal(fields.length, 3);
  assert.equal(form.autocomplete, 'off');
  assert.ok(fields.every(field => field.type === 'password' && field.autocomplete === 'off'));
  const first = ['SYNTH_ONLY_AC6_FIRST_PUSH', '987143', '9999534979814874'];
  const second = ['SYNTH_ONLY_AC6_OTHER_PUSH', '427691', '9999705486179320'];
  first.forEach((value, index) => { fields[index].value = value; });
  assert.deepEqual(await mcpStatus(socketPath), { complete: false });
  await exportButton.fire('click');
  assert.deepEqual(fields.map(field => field.value), first);
  const preview = readFileSync(join(directory, 'preview.svg'), 'utf8');
  assert.match(preview, /^<svg xmlns="http:\/\/www.w3.org\/2000\/svg"/);
  assert.equal(preview.match(/Данные скрыты/g)?.length, 3);
  assert.doesNotMatch(preview, /<script|<foreignObject|<input/);
  second.forEach((value, index) => { fields[index].value = value; });
  page.selectPath(join(directory, 'other.svg'));
  await exportButton.fire('click');
  assert.equal(readFileSync(join(directory, 'other.svg'), 'utf8'), preview);
  await form.fire('submit');
  assert.deepEqual(fields.map(field => field.value), ['', '', '']);
  const modelOutput = await mcpStatus(socketPath);
  assert.deepEqual(modelOutput, { complete: true });
  assert.deepEqual(page.ipc, [
    ['canvas:private-preview', id], ['canvas:private-preview', id], ['canvas:private-complete', id],
  ]);
  assert.equal(toolRequests.length, 2);
  const output = JSON.stringify({ preview, modelOutput, ipc: page.ipc, toolRequests, canvas: page.canvas.screen });
  for (const value of [...first, ...second]) assert.equal(output.includes(value), false);
});

test('preview refuses a stale screen ID and a non-private screen', async () => {
  const canvas = createCanvas(() => {});
  const old = canvas.show('private');
  const gallery = canvas.show('gallery');
  const unexpected = () => assert.fail('opened export picker for unsupported canvas');
  assert.ok((await canvas.savePrivatePreview(old, unexpected)).error);
  assert.ok((await canvas.savePrivatePreview(gallery, unexpected)).error);
  assert.deepEqual(canvas.privateStatus(), { complete: false });
});
