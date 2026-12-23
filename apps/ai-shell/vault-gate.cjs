'use strict';

const { app, BrowserWindow, ipcMain } = require('electron');
const { connect } = require('node:net');
const { mkdtempSync, readFileSync, rmSync, writeFileSync } = require('node:fs');
const { uptime, userInfo } = require('node:os');
const { join } = require('node:path');
const { pathToFileURL } = require('node:url');
const { createSetup, snapshotLinks } = require('./setup.cjs');

const profile = mkdtempSync(join(process.env.RUNTIME_DIRECTORY, 'vault-gate-'));
const page = pathToFileURL(join(__dirname, 'vault-gate.html')).href;
app.setPath('userData', profile);
app.setPath('sessionData', profile);

function request(payload) {
  return new Promise((resolve, reject) => {
    const socket = connect('/run/anos-vault-control.sock');
    let reply = '';
    socket.setEncoding('utf8');
    socket.setTimeout(240_000, () => socket.destroy(new Error('timeout')));
    socket.once('connect', () => socket.write(JSON.stringify(payload) + '\n'));
    socket.once('error', reject);
    socket.on('data', chunk => {
      reply += chunk;
      if (reply.length > 2048) socket.destroy(new Error('invalid response'));
    });
    socket.once('end', () => {
      try { resolve(JSON.parse(reply)); } catch (error) { reject(error); }
    });
  });
}

app.whenReady().then(async () => {
  const win = new BrowserWindow({
    kiosk: true, autoHideMenuBar: true,
    webPreferences: {
      preload: join(__dirname, 'vault-preload.cjs'),
      sandbox: true, contextIsolation: true, nodeIntegration: false,
      devTools: false,
    },
  });
  win.setMenu(null);
  win.webContents.setWindowOpenHandler(() => ({ action: 'deny' }));
  for (const event of ['will-navigate', 'will-frame-navigate', 'will-redirect']) {
    win.webContents.on(event, navigation => navigation.preventDefault());
  }
  const setup = createSetup(profile);
  const trusted = event => event.sender === win.webContents &&
    event.senderFrame === win.webContents.mainFrame && event.senderFrame.url === page;
  ipcMain.handle('vault:network-paint', (event, connected) => {
    if (!trusted(event) || typeof connected !== 'boolean') return false;
    try {
      writeFileSync(join(process.env.RUNTIME_DIRECTORY, 'vault-network-paint.json'),
        JSON.stringify({ networkScreenBootSeconds: uptime(), connected }),
        { mode: 0o600, flag: 'wx' });
      return true;
    } catch {
      return false;
    }
  });
  let busy = false;
  let networkBusy = false;
  ipcMain.handle('vault:boot-log', async event => {
    if (!trusted(event)) return { error: 'Request denied.' };
    if (busy || networkBusy) return { error: 'Please wait for the current action to finish.' };
    busy = true;
    try {
      return await request({ action: 'boot-log' });
    } catch {
      return { error: 'Журнал загрузки недоступен.' };
    } finally {
      busy = false;
    }
  });
  ipcMain.handle('vault:network', async (event, action, bssid, password) => {
    if (!trusted(event)) return { error: 'Request denied.' };
    if (action === 'status') return snapshotLinks();
    if (networkBusy || busy) return { error: 'Please wait for the current action to finish.' };
    networkBusy = true;
    try {
      if (action === 'scan') return { networks: await setup.listWifi() };
      if (action === 'connect') {
        await setup.connectWifi(bssid, password, userInfo().username, false);
        return snapshotLinks();
      }
      return { error: 'Request denied.' };
    } catch (error) {
      return { error: error.code ? 'Network service is unavailable.' : error.message };
    } finally {
      networkBusy = false;
    }
  });
  ipcMain.handle('vault:locale', async event => {
    if (!trusted(event)) return { error: 'Request denied.' };
    let language = 'en';
    try {
      const answer = await request({ action: 'language' });
      if (typeof answer.language === 'string') language = answer.language;
    } catch {}
    try {
      const locale = JSON.parse(readFileSync(join(__dirname, 'locales', language + '.json'), 'utf8'));
      return { language, strings: locale.strings || {} };
    } catch { return { language: 'en', strings: {} }; }
  });
  ipcMain.handle('vault:request', async (event, payload) => {
    if (!trusted(event)) return { error: 'Request denied.' };
    if (busy || networkBusy) return { error: 'Please wait for the current action to finish.' };
    busy = true;
    try {
      const result = await request(payload);
      if (result.state === 'open') app.exit(0);
      return result;
    } catch {
      return { error: 'The vault service is not responding. Please try again.' };
    } finally {
      busy = false;
    }
  });
  await win.loadURL(page);
}).catch(() => app.exit(1));

app.on('window-all-closed', () => app.exit(1));
process.on('exit', () => rmSync(profile, { recursive: true, force: true }));
