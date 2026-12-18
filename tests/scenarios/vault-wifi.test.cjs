'use strict';

const assert = require('node:assert/strict');
const { readFileSync } = require('node:fs');
const { join } = require('node:path');
const { test } = require('node:test');
const vm = require('node:vm');

const directory = join(__dirname, '../../apps/ai-shell');
const source = readFileSync(join(directory, 'vault-gate.cjs'), 'utf8');

async function gate(network) {
  const handlers = new Map();
  const mainFrame = {};
  const contents = { mainFrame, setWindowOpenHandler() {}, on() {} };
  class BrowserWindow {
    webContents = contents;
    setMenu() {}
    async loadURL(url) { mainFrame.url = url; }
  }
  const modules = {
    electron: {
      app: { whenReady: async () => {}, setPath() {}, on() {}, exit: assert.fail },
      BrowserWindow,
      ipcMain: { handle: (name, handler) => handlers.set(name, handler) },
    },
    'node:fs': { mkdtempSync: () => '/tmp/vault-wifi-test', rmSync() {} },
    'node:os': { userInfo: () => ({ username: 'anos-kiosk' }) },
    './setup.cjs': { createSetup: () => network, snapshotLinks: () => ({ link: false }) },
  };
  vm.runInNewContext(source, {
    require: name => modules[name] || require(name),
    process: { env: { RUNTIME_DIRECTORY: '/tmp' }, on() {} },
    __dirname: directory,
  });
  await new Promise(resolve => setImmediate(resolve));
  return { handlers, event: { sender: contents, senderFrame: mainFrame } };
}

test('the locked screen can scan and connect without saving a password', async () => {
  const wifi = { bssid: '02:00:00:00:00:42', name: 'ANOS test', security: 'WPA2' };
  const { handlers, event } = await gate({
    listWifi: async () => [wifi],
    connectWifi: async (...args) => assert.deepEqual(args, [wifi.bssid, 'synthetic-password', 'anos-kiosk', false]),
  });
  const run = handlers.get('vault:network');
  assert.equal((await run(event, 'status')).link, false);
  assert.deepEqual((await run(event, 'scan')).networks, [wifi]);
  assert.equal((await run(event, 'connect', wifi.bssid, 'synthetic-password')).error, undefined);
  assert.ok((await run({ ...event, senderFrame: { url: event.senderFrame.url } }, 'scan')).error);
  assert.ok((await run(event, 'importVpn')).error);
});

test('unlock and changes to Wi-Fi cannot race a connection on the locked screen', async () => {
  let finishConnect;
  const { handlers, event } = await gate({
    connectWifi: () => new Promise(resolve => { finishConnect = resolve; }),
  });
  const run = handlers.get('vault:network');
  const pending = run(event, 'connect', '02:00:00:00:00:42', 'synthetic-password');
  assert.ok((await handlers.get('vault:request')(event, { action: 'unlock' })).error);
  assert.ok((await run(event, 'scan')).error);
  finishConnect();
  await pending;
});
