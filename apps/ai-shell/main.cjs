'use strict';

const { app, BrowserWindow, dialog, ipcMain, powerMonitor, session } = require('electron');
const { execFile, spawn } = require('node:child_process');
const { once } = require('node:events');
const { mkdirSync, mkdtempSync, readdirSync, readFileSync, realpathSync, rmSync, writeFileSync } = require('node:fs');
const { createServer, createConnection } = require('node:net');
const { tmpdir, userInfo } = require('node:os');
const { dirname, join, resolve, sep } = require('node:path');
const { createSetup } = require('./setup.cjs');
const { modelFor, models, modelCommand, selectModel, fallbackFor, checkConsoleKey } = require('./provider.cjs');
const { startOpenCodeServer } = require('./opencode-server.cjs');
const { createOpenCodeOutput } = require('./opencode-output.cjs');
const { subscribeToText } = require('./opencode-stream.cjs');
const { siteCommand, createWebTabs } = require('./web-tabs.cjs');
const { youtubeCommand } = require('./youtube.cjs');
const { createCanvas, canvasCommand } = require('./canvas.cjs');
const { createWorkbench, workbenchCommand } = require('./workbench.cjs');
const { createActionGate, invoices } = require('./action-gate.cjs');
const { printerInfo, printPDF, discoverPrinters, scan, usbFiles, usbRead } = require('./peripherals.cjs');
const { createStartupMetrics } = require('./startup-metrics.cjs');
const { checkHardwareVideo } = require('./video-check.cjs');
const { createSessionUsage } = require('./session-usage.cjs');
const { VoiceInput } = require('./voice-input.cjs');
const { readVaultState, writeVaultState } = require('./vault-state.cjs');

const root = resolve(__dirname, '../..');
const runtime = mkdtempSync(join(process.env.RUNTIME_DIRECTORY || tmpdir(), 'anos-'));
const recordStartup = createStartupMetrics(process.env.RUNTIME_DIRECTORY || runtime);
const vault = process.env.ANOS_VAULT_DATA;
const profile = join(vault || runtime, 'electron');
if (vault) {
  // Avoid creating a plaintext fallback directory if the mount is missing.
  try { mkdirSync(profile, { mode: 0o700 }); } catch (error) {
    if (error.code !== 'EEXIST') throw error;
  }
  app.commandLine.appendSwitch('disk-cache-dir', join(runtime, 'cache'));
} else {
  mkdirSync(profile, { mode: 0o700 });
}
app.setPath('userData', profile);
app.setPath('sessionData', profile);
const localeDirectory = join(__dirname, 'locales');
function localeCatalog() {
  try {
    return readdirSync(localeDirectory)
      .filter(name => /^[a-z]{2,3}(?:-[A-Za-z0-9]{2,8})?\.json$/.test(name))
      .map(name => {
        const code = name.slice(0, -5);
        let title = code;
        try { title = String(JSON.parse(readFileSync(join(localeDirectory, name), 'utf8')).name || code); } catch {}
        return { code, name: title };
      });
  } catch { return []; }
}

function vaultControlRequest(payload, timeoutMs = 4000) {
  return new Promise((resolve, reject) => {
    const socket = createConnection('/run/anos-vault-control.sock');
    let reply = '';
    socket.setEncoding('utf8');
    socket.setTimeout(timeoutMs, () => socket.destroy(new Error('vault control timeout')));
    socket.once('connect', () => socket.write(JSON.stringify(payload) + '\n'));
    socket.once('error', reject);
    socket.on('data', chunk => { reply += chunk; if (reply.length > 1024 * 1024) socket.destroy(new Error('vault control reply too large')); });
    socket.once('end', () => { try { resolve(JSON.parse(reply)); } catch (error) { reject(error); } });
  });
}
const preferences = { sandbox: true, contextIsolation: true, nodeIntegration: false };
const opencodeProxy = process.env.ANOS_OPENCODE_PROXY;
const localProxy = opencodeProxy?.match(/^http:\/\/127\.0\.0\.1:([1-9]\d{0,4})$/);
if (opencodeProxy && (!localProxy || Number(localProxy[1]) > 65535)) {
  throw new Error('Для OpenCode требуется HTTP-прокси на 127.0.0.1');
}

function lockNavigation(contents) {
  contents.setWindowOpenHandler(() => ({ action: 'deny' }));
  for (const event of ['will-navigate', 'will-frame-navigate', 'will-redirect']) {
    contents.on(event, navigation => navigation.preventDefault());
  }
}

function listenForTools(socketPath, perform, signal) {
  return createServer(connection => {
    connection.on('error', () => connection.destroy());
    connection.setTimeout(95_000, () => connection.destroy());
    let input = '';
    function reply(value) {
      if (!connection.destroyed) connection.end(JSON.stringify(value) + '\n');
    }
    const cancel = () => connection.destroy();
    signal.addEventListener('abort', cancel, { once: true });
    connection.once('close', () => signal.removeEventListener('abort', cancel));
    if (signal.aborted) {
      cancel();
      return;
    }
    connection.setEncoding('utf8');
    connection.on('data', chunk => {
      input += chunk;
      if (input.length > 4096) return connection.destroy();
      const end = input.indexOf('\n');
      if (end < 0) return;
      connection.pause();
      Promise.resolve()
        .then(() => perform(JSON.parse(input.slice(0, end))))
        .then(result => reply({ result }), () => reply({ error: 'Действие отклонено' }));
    });
  }).listen(socketPath);
}

async function runAgent(prompt, signal, model, apiKey, proxy, onText, stageTools) {
  const taskDir = mkdtempSync(join(runtime, 'task-'));
  const socketPath = join(taskDir, 'm.sock');
  const config = JSON.parse(readFileSync(join(root, 'agent/opencode/opencode.json'), 'utf8'));
  const browserCommand = [process.env.ANOS_PYTHON || 'python3', join(root, 'services/mcp/browser/server.py')];
  const restrictedEnvironment = ['-u', 'OPENCODE_PASSWORD'];
  if (apiKey) restrictedEnvironment.push('-u', 'OPENCODE_API_KEY');
  if (proxy) restrictedEnvironment.push('-u', 'HTTP_PROXY', '-u', 'HTTPS_PROXY', '-u', 'NO_PROXY');
  config.mcp = { servers: { anos_browser: {
    type: 'local',
    command: restrictedEnvironment.length ? ['env', ...restrictedEnvironment, ...browserCommand] : browserCommand,
    environment: { ANOS_BROWSER_SOCKET: socketPath, ...(stageTools ? { ANOS_STAGE3_TOOLS: '1' } : {}) },
    codemode: false,
    protocol: 'legacy',
  } } };
  if (stageTools) {
    config.mcp.servers.anos_canvas = {
      type: 'local',
      command: ['env', ...restrictedEnvironment, process.env.ANOS_PYTHON || 'python3', join(root, 'services/mcp/canvas/server.py')],
      environment: { ANOS_CANVAS_SOCKET: socketPath },
      codemode: false,
      protocol: 'legacy',
    };
    for (const service of ['anos_cloud', 'anos_workbench']) {
      config.mcp.servers[service] = {
        type: 'local',
        command: ['env', ...restrictedEnvironment, process.env.ANOS_PYTHON || 'python3', join(root, 'services/mcp/workbench/server.py')],
        environment: { ANOS_WORKBENCH_SOCKET: socketPath, ANOS_WORKBENCH_SERVICE: service },
        codemode: false,
        protocol: 'legacy',
      };
    }
  }
  // Постоянная сессия оператора: рабочий каталог и хранилище OpenCode
  // живут в Сейфе (ANOS_VAULT_DATA), а не в удаляемом taskDir.
  const working = vault ? join(vault, 'opencode/work') : join(taskDir, 'work');
  const configDir = join(taskDir, 'config');
  mkdirSync(working, { recursive: true });
  mkdirSync(join(configDir, 'opencode'), { recursive: true });
  writeFileSync(join(configDir, 'opencode/opencode.json'), JSON.stringify(config), { mode: 0o600 });

  const server = listenForTools(socketPath, request => {
    signal.throwIfAborted();
    if (!stageTools) throw new Error('Действие недоступно.');
    return stageTools(request);
  }, signal);
  try {
    await once(server, 'listening', { signal });
    return await callOpenCode(prompt, working, configDir, taskDir, signal, model, apiKey, proxy, onText, Object.keys(config.mcp.servers));
  } finally {
    server.close();
    rmSync(taskDir, { recursive: true, force: true });
  }
}

async function callOpenCode(prompt, cwd, configDir, taskDir, signal, model, apiKey, proxy, onText, mcpNames) {
  const executable = process.env.ANOS_OPENCODE || 'opencode';
  const env = {
    PATH: process.env.PATH,
    LANG: 'C.UTF-8',
    HOME: taskDir,
    XDG_CONFIG_HOME: configDir,
    XDG_CONFIG_DIRS: configDir,
    OPENCODE_CONFIG_PROJECT_DISABLE: '1',
    OPENCODE_DISABLE_CLAUDE_CODE: '1',
    OPENCODE_DISABLE_AUTOUPDATE: '1',
    XDG_STATE_HOME: join(taskDir, 'state'),
    XDG_DATA_HOME: join(taskDir, 'data'),
    XDG_CACHE_HOME: join(taskDir, 'cache'),
    TMPDIR: taskDir,
    ...(proxy ? { HTTP_PROXY: proxy, HTTPS_PROXY: proxy, NO_PROXY: 'localhost,127.0.0.1,::1' } : {}),
    ...(apiKey ? { OPENCODE_API_KEY: apiKey } : {}),
  };
  if (vault) {
    const dir = join(vault, 'opencode');
    for (const name of ['', 'state', 'data', 'cache']) mkdirSync(join(dir, name), { recursive: true, mode: 0o700 });
    Object.assign(env, {
      HOME: dir,
      XDG_STATE_HOME: join(dir, 'state'),
      XDG_DATA_HOME: join(dir, 'data'),
      XDG_CACHE_HOME: join(dir, 'cache'),
    });
  }
  const server = await startOpenCodeServer({ executable, cwd, env, signal, mcpNames });
  const streaming = new AbortController();
  let eventStream;
  const disconnect = () => streaming.abort();
  signal.addEventListener('abort', disconnect, { once: true });
  try {
    if (process.argv.includes('--mcp-smoke')) return { text: 'MCP_READY', status: 'Задача завершена' };
    if (process.argv.includes('--agent-smoke')) console.log('ANOS_MCP_READY');
    let liveText = '';
    let toolStarted = false;
    if (onText) {
      // This OpenCode server runs exactly one CLI request for this turn.
      const deadline = setTimeout(disconnect, 1500);
      try {
        eventStream = await subscribeToText(server, streaming.signal, delta => {
          liveText = (liveText + delta).slice(-16000);
          onText(liveText);
        }, () => { toolStarted = true; });
      } catch {
        // The CLI still supplies completed text parts and the final reply.
      } finally {
        clearTimeout(deadline);
      }
    }
    signal.throwIfAborted();
    const child = spawn(executable, [
      'run', '--server', server.url, '--agent', 'assistant', '--format', 'json',
      ...(vault ? ['--session', 'ses_anos_operator'] : []),
      '--model', model, '--', prompt,
    ], {
      cwd,
      detached: true,
      stdio: ['ignore', 'pipe', 'pipe'],
      env: server.env,
    });
    const cancel = () => {
      if (!child.pid) return;
      try {
        process.kill(-child.pid, 'SIGKILL');
      } catch (error) {
        if (error.code !== 'ESRCH') throw error;
      }
    };
    signal.addEventListener('abort', cancel, { once: true });
    if (signal.aborted) cancel();
    const parser = createOpenCodeOutput(text => {
      if (!liveText) onText?.(text);
    });
    let diagnostics = '';
    child.stdout.setEncoding('utf8');
    child.stdout.on('data', chunk => parser.push(chunk));
    child.stderr.setEncoding('utf8');
    child.stderr.on('data', chunk => { diagnostics = (diagnostics + chunk).slice(-4000); });
    try {
      const [code] = await once(child, 'close');
      const output = parser.finish();
      const { usage } = output;
      if (signal.aborted) return { status: signal.reason, usage };
      if (process.argv.includes('--agent-smoke')) console.log('ANOS_AGENT_TRACE ' + JSON.stringify(output.tools));
      if (process.argv.includes('--agent-smoke')) console.log('ANOS_USAGE ' + JSON.stringify(output.usage));
      const failures = [
        [/invalid api key|unauthorized|authentication failed|\b401\b/i, 'OpenCode отклонил ключ. Проверьте его в настройках.'],
        [/reconnect opencode console/i, 'OpenCode просит переподключить Console. Проверьте тип и доступ ключа.'],
        [/insufficient (?:credits|balance)|payment required|\b402\b/i, 'OpenCode сообщил о проблеме с балансом аккаунта.'],
        [/blocked by .*policy|permission denied|tool .*not (?:available|found)|unavailable tool/i, 'Действие отклонено правилами ANOS.'],
        [/free usage limit reached|rate.limit|quota exceeded|\b429\b/i, 'OpenCode сообщил об ограничении квоты или частоты запросов.', true],
        [/model.{0,70}(?:not found|unavailable|does not exist|not supported)|ModelNotFound/i, 'Выбранная модель сейчас недоступна.', true],
        [/ENOTFOUND|ECONNREFUSED|ERR_PROXY|failed to connect|ENETUNREACH|\b50[234]\b/i, 'OpenCode потерял связь с сервером. Проверьте сеть и Hiddify.', true],
      ];
      const failure = failures.find(([pattern]) => pattern.test(diagnostics) || pattern.test(output.error));
      if (failure) {
        const retry = !!failure[2] && !!eventStream && !toolStarted && !usage.steps &&
          !liveText && !output.text && !Object.values(output.tools).some(Boolean);
        return { status: failure[1], usage, retry };
      }
      if (code !== 0 || output.error || output.malformed || !output.text) {
        return { status: 'OpenCode завершился без ответа. Проверьте настройки подключения.', usage };
      }
      return { text: output.text, status: 'Задача завершена', usage };
    } finally {
      signal.removeEventListener('abort', cancel);
    }
  } finally {
    disconnect();
    eventStream?.close();
    signal.removeEventListener('abort', disconnect);
    server.stop();
  }
}

app.whenReady().then(async () => {
  const idleLock = () => { if (current) { idlePending = true; return; } app.quit(); };
  if (vault) {
    const lock = () => app.quit();
    process.on('SIGUSR2', idleLock);
    powerMonitor.on('suspend', lock);
    powerMonitor.on('resume', lock);
    const idle = spawn('/usr/bin/swayidle', ['timeout', '300', 'kill -USR2 ' + process.pid], {
      stdio: 'ignore',
    });
    let quitting = false;
    const onIdleMonitorFailure = () => { if (!quitting) lock(); };
    idle.once('error', onIdleMonitorFailure);
    idle.once('exit', onIdleMonitorFailure);
    app.once('before-quit', () => {
      quitting = true;
      idle.kill();
    });
  }
  const win = new BrowserWindow({
    width: 1200,
    height: 800,
    minWidth: 700,
    kiosk: process.argv.includes('--kiosk'),
    autoHideMenuBar: true,
    webPreferences: { ...preferences, backgroundThrottling: false, preload: join(__dirname, 'preload.cjs') },
  });
  const isSmoke = ['--smoke', '--agent-smoke', '--mcp-smoke', '--video-smoke'].some(flag => process.argv.includes(flag));
  let showCanvas = false;
  let showWorkbench = false;
  let webFullscreen = false;
  let webFullscreenTop = 46;
  let setupVisible = !isSmoke;
  const savedUi = readVaultState(vault, 'ui.json', {});
  let chatPercent = Number.isInteger(savedUi.chatPercent) && savedUi.chatPercent >= 30 && savedUi.chatPercent <= 60
    ? savedUi.chatPercent : 40;
  let restoringTabs = false;
  const webTabs = createWebTabs(win, () => { showCanvas = false; showWorkbench = false; }, changeTabs, cancelOnEscape, Boolean(vault));
  const workbench = createWorkbench(root, runtime, state => {
    if (!win.isDestroyed()) win.webContents.send('workbench:changed', state);
  }, vault);
  const voiceInput = new VoiceInput(runtime, state => {
    if (!win.isDestroyed()) win.webContents.send('voice:status', state);
  });
  const journal = readVaultState(vault, 'journal.json', []);
  const usbInventory = process.env.ANOS_USB_INVENTORY || '/run/anos-usb/inventory.json';
  async function pickUsbFile(title) {
    const usbRoot = resolve(dirname(usbInventory));
    const volumes = usbFiles(usbInventory);
    const start = volumes.length ? join(usbRoot, 'vol-' + volumes[0].id) : usbRoot;
    const result = await dialog.showOpenDialog(win, {
      title, defaultPath: start, properties: ['openFile'], buttonLabel: 'Выбрать',
    });
    if (result.canceled || !result.filePaths?.length) return { canceled: true };
    try {
      const picked = realpathSync(result.filePaths[0]);
      if (!picked.startsWith(usbRoot + sep)) return { error: 'Выберите файл с USB-флешки.' };
      return { path: picked };
    } catch {
      return { error: 'Не удалось открыть выбранный файл.' };
    }
  }
  let latestUSB = '';
  let printer;
  const demoReceipts = new Set();
  const gate = createActionGate({
    changed: card => { if (!win.isDestroyed()) win.webContents.send('confirm:changed', card); },
    journal: entry => {
      journal.push(entry);
      if (journal.length > 100) journal.shift();
      writeVaultState(vault, 'journal.json', journal);
      if (!win.isDestroyed()) win.webContents.send('journal:changed', journal);
    },
  });
  const money = new Intl.NumberFormat('ru', { style: 'currency', currency: 'RUB' });
  function refreshUSB() {
    const volumes = usbFiles(usbInventory);
    const serialized = JSON.stringify(volumes);
    if (serialized !== latestUSB && !win.isDestroyed()) {
      latestUSB = serialized;
      win.webContents.send('usb:changed', volumes);
    }
  }
  const usbTimer = setInterval(refreshUSB, 2300).unref();
  function issueInvoice(id) {
    if (!Object.hasOwn(invoices, id)) return { error: 'Демонстрационный счёт недоступен.' };
    const invoice = invoices[id];
    if (demoReceipts.has(invoice.reference)) return { error: 'Этот демонстрационный счёт уже оплачен.' };
    gate.issue({
      payload: invoice, readCurrent: () => demoReceipts.has(invoice.reference) ? null : invoice, bank: true,
      card: {
        title: 'Демонстрационная оплата',
        rows: [['Счёт', invoice.reference], ['Получатель', invoice.recipient], ['Сумма', money.format(invoice.amountMinor / 100)]],
        notice: 'Учебный банк. Денежного перевода не будет.',
      },
      execute(payload) {
        demoReceipts.add(payload.reference);
        return { status: 'Учебный платёж проведён.' };
      },
    });
  }
  const canvas = createCanvas((screen, open) => {
    if (win.isDestroyed()) return;
    if (open) {
      showCanvas = true;
      showWorkbench = false;
    }
    win.webContents.send('canvas:changed', screen);
    changeTabs(webTabs.state());
  });
  function changeTabs(state) {
    if (win.isDestroyed()) return;
    if (!state.tabs.length) webFullscreen = false;
    win.webContents.send('tabs:changed', { ...state, showCanvas, showWorkbench, webFullscreen });
    layout();
    if (!restoringTabs && vault) {
      const list = webTabs.snapshot();
      const activeIndex = state.tabs.findIndex(tab => tab.id === state.active);
      writeVaultState(vault, 'web-tabs.json', { tabs: list, active: activeIndex });
    }
  }
  const layout = () => {
    const [width, height] = win.getContentSize();
    if (webFullscreen && webTabs.state().tabs.length > 0 && !setupVisible && !showCanvas && !showWorkbench) {
      const top = Math.max(0, Math.min(300, Math.round(webFullscreenTop)));
      webTabs.layout({ x: 0, y: top, width, height: Math.max(1, height - top) }, true);
      return;
    }
    const chatWidth = Math.floor(width * chatPercent / 100);
    const bounds = { x: chatWidth, y: 0, width: width - chatWidth, height };
    webTabs.layout(bounds, !setupVisible && !showCanvas && !showWorkbench);
  };
  win.setMenu(null);
  win.on('resize', layout);
  layout();

  const setup = createSetup(runtime, session.fromPartition('anos-network-probe'), opencodeProxy, vault);
  void setup.restore(userInfo().username).catch(() => {});
  const providerProbe = session.fromPartition('anos-provider-probe');
  const trusted = event => event.sender === win.webContents && event.senderFrame === win.webContents.mainFrame;
  ipcMain.handle('diagnostic:startup', (event, sample) => trusted(event) && recordStartup(sample));
  ipcMain.handle('chat:load', event => trusted(event) ? readVaultState(vault, 'chat.json', []) : []);
  ipcMain.handle('chat:save', (event, messages) => {
    if (!trusted(event) || !Array.isArray(messages)) return false;
    const rows = messages.filter(row => row && ['user', 'assistant'].includes(row.role) &&
      typeof row.text === 'string').slice(-200).map(row => ({ role: row.role, text: row.text.slice(0, 10000) }));
    writeVaultState(vault, 'chat.json', rows);
    return true;
  });
  async function restoreSavedTabs() {
    if (!vault) return;
    const saved = readVaultState(vault, 'web-tabs.json', null);
    if (!saved || !Array.isArray(saved.tabs) || !saved.tabs.length) return;
    restoringTabs = true;
    const controller = new AbortController();
    try {
      for (const item of saved.tabs.slice(0, 5)) {
        try {
          const url = new URL(item.url);
          if (!['http:', 'https:'].includes(url.protocol)) continue;
          let reply;
          for (let attempt = 0; attempt < 6; attempt++) {
            reply = await webTabs.open(url, controller.signal, setup.proxy());
            if (reply?.status === 'Сайт открыт') break;
            await new Promise(resolve => setTimeout(resolve, 1500));
          }
        } catch (error) {
          // A saved tab that can no longer be opened must not block the rest.
        }
      }
      const opened = webTabs.state().tabs;
      if (Number.isInteger(saved.active) && opened[saved.active]) webTabs.select(opened[saved.active].id);
    } finally {
      restoringTabs = false;
    }
    const tabs = webTabs.snapshot();
    const activeIndex = webTabs.state().tabs.findIndex(tab => tab.id === webTabs.state().active);
    writeVaultState(vault, 'web-tabs.json', { tabs, active: activeIndex });
  }
  const setupHandler = (channel, action) => ipcMain.handle(channel, async (event, ...args) => {
    if (!trusted(event)) return { error: 'Запрос отклонён' };
    try { return await action(...args); } catch (error) {
      return { error: error.code ? 'Сетевая служба не ответила или запретила действие.' : error.message };
    }
  });
  setupHandler('voice:record', language => voiceInput.record(language));
  setupHandler('voice:cancel', () => voiceInput.cancel());
  const savedProvider = readVaultState(vault, 'provider.json', {});
  let sessionKey = savedProvider.key;
  let selectedModel = selectModel(savedProvider.model, Boolean(sessionKey))?.id || modelFor(sessionKey);
  let reserveModel = selectModel(savedProvider.reserve, false)?.id || '';
  const usage = createSessionUsage();
  if (savedProvider.limitUSD != null) usage.setLimit(savedProvider.limitUSD);
  const providerStatus = () => ({
    mode: selectModel(selectedModel, true).paid ? 'key' : 'free',
    hasKey: !!sessionKey, model: selectedModel, reserveModel, models, persistent: Boolean(vault),
    limitUSD: usage.snapshot().limitUSD,
  });
  setupHandler('usage:status', usage.snapshot);
  function runUpdateRoot(args, timeout = 600000) {
    return new Promise(resolve => {
      execFile('/usr/local/bin/anos-root',
        ['--timeout', String(Math.ceil(timeout / 1000) - 1), '/opt/anos/bin/anos-update.py', ...args],
        { timeout: timeout + 30000, maxBuffer: 1024 * 1024, killSignal: 'SIGKILL' },
        (error, stdout, stderr) => {
          const rc = error ? (typeof error.code === 'number' ? error.code : 1) : 0;
          resolve({ rc, stdout: stdout || '', stderr: stderr || '' });
        });
    });
  }
  async function updateStatusSnapshot() {
    const result = await runUpdateRoot(['status'], 30000);
    if (result.rc) return { error: result.stderr.trim() || 'Не удалось получить статус обновления.' };
    try { return JSON.parse(result.stdout); } catch { return { error: 'Некорректный ответ службы обновления.' }; }
  }
  function updateFailure(result, fallback) {
    const text = (result.stderr || result.stdout || '').trim();
    return text.split('\n').filter(Boolean).slice(-1)[0] || fallback;
  }
  setupHandler('update:status', () => updateStatusSnapshot());
  setupHandler('update:check', async () => {
    const result = await runUpdateRoot(['check'], 120000);
    if (result.rc) return { error: updateFailure(result, 'Проверка обновлений не удалась.') };
    return { ...(await updateStatusSnapshot()), message: result.stdout.trim().split('\n').filter(Boolean).slice(-1)[0] || '' };
  });
  setupHandler('update:install', async () => {
    const result = await runUpdateRoot(['install'], 600000);
    if (result.rc) return { error: updateFailure(result, 'Не удалось установить обновление.') };
    return { ...(await updateStatusSnapshot()), message: result.stdout.trim().split('\n').filter(Boolean).slice(-1)[0] || '' };
  });
  setupHandler('update:reboot', () => {
    setTimeout(() => execFile('/usr/local/bin/anos-root',
      ['--timeout', '60', 'systemctl reboot --no-block'], () => {}), 300);
    return { accepted: true };
  });
  setupHandler('setup:check', () => setup.check());
  let finishVideoCheck;
  const videoCheck = new Promise(resolve => { finishVideoCheck = resolve; });
  setupHandler('setup:video-status', () => videoCheck);
  setupHandler('setup:wifi', () => setup.listWifi());
  setupHandler('setup:connect-wifi', (bssid, password) => setup.connectWifi(bssid, password, userInfo().username));
  setupHandler('setup:connect-vpn', url => {
    stop('Подключение меняется');
    return setup.connectVpn(url);
  });
  setupHandler('setup:import-vpn', async () => {
    const picked = await pickUsbFile('Файл подписки Hiddify — выберите файл на USB-флешке');
    if (picked.canceled || picked.error) return picked;
    stop('Подключение меняется');
    return setup.importVpn(picked.path);
  });
  setupHandler('setup:disconnect-vpn', () => {
    stop('Подключение меняется');
    return setup.forgetVpn();
  });
  function setProvider(mode, key, options) {
    if (typeof key !== 'string' || (mode !== 'free' && mode !== 'key')) return { error: 'Неизвестный режим модели.' };
    const updatedKey = mode === 'key' ? (key || sessionKey) : undefined;
    if (mode === 'key' && !/^[\x21-\x7e]{1,512}$/.test(updatedKey || '')) {
      return { error: 'Укажите один ключ OpenCode Console без пробелов.' };
    }
    const primary = selectModel(options?.model ?? modelFor(updatedKey), Boolean(updatedKey));
    const reserve = options?.reserve ?? reserveModel;
    if (!primary || primary.paid !== (mode === 'key')) return { error: 'Выберите модель для этого режима.' };
    if (reserve !== '' && !selectModel(reserve, false)) return { error: 'Резервная модель должна быть бесплатной.' };
    if (options && !usage.setLimit(options.limitUSD)) return { error: 'Введите положительный лимит в долларах или оставьте поле пустым.' };
    const nextReserve = reserve === primary.id ? '' : reserve;
    writeVaultState(vault, 'provider.json', {
      key: updatedKey, model: primary.id, reserve: nextReserve, limitUSD: usage.snapshot().limitUSD,
    });
    sessionKey = updatedKey;
    selectedModel = primary.id;
    reserveModel = nextReserve;
    return providerStatus();
  }
  setupHandler('i18n:get', async () => {
    let language = 'en';
    try {
      const answer = await vaultControlRequest({ action: 'language' });
      if (typeof answer.language === 'string') language = answer.language;
    } catch {}
    const languages = localeCatalog();
    if (!languages.some(item => item.code === language)) language = 'en';
    try {
      const locale = JSON.parse(readFileSync(join(localeDirectory, language + '.json'), 'utf8'));
      return { language, languages, strings: locale.strings || {} };
    } catch { return { language: 'en', languages, strings: {} }; }
  });
  setupHandler('i18n:set', async language => {
    if (typeof language !== 'string' || !localeCatalog().some(item => item.code === language)) {
      return { error: 'Unknown language.' };
    }
    const answer = await vaultControlRequest({ action: 'set-language', language });
    if (answer.error) return answer;
    return { language: answer.language || language };
  });
  setupHandler('state-guard-status', async () => vaultControlRequest({ action: 'state-guard-status' }));
  setupHandler('state-guard-policy', async preserve => vaultControlRequest({ action: 'state-guard-policy', preserve }));
  setupHandler('state-guard-restore', async () => vaultControlRequest({ action: 'state-guard-restore' }));
  setupHandler('setup:provider', setProvider);
  setupHandler('setup:provider-status', providerStatus);
  setupHandler('setup:import-provider', async () => {
    const picked = await pickUsbFile('Файл ключа OpenCode — выберите файл на USB-флешке');
    if (picked.canceled || picked.error) return picked;
    const key = setup.readOpenCodeKey(picked.path);
    return key ? setProvider('key', key) : { error: 'Файл ключа пуст.' };
  });
  setupHandler('setup:import-vpn-usb', async (volume, name) => {
    const { bytes } = await usbRead(usbInventory, volume, name);
    return setup.connectVpn(bytes.toString('utf8'));
  });
  setupHandler('setup:import-provider-usb', async (volume, name) => {
    const { bytes } = await usbRead(usbInventory, volume, name);
    const key = bytes.toString('utf8').trim();
    return key ? setProvider('key', key) : { error: 'Файл ключа пуст.' };
  });
  setupHandler('setup:verify-provider', async () => {
    const key = sessionKey;
    const proxy = setup.proxy();
    const result = await checkConsoleKey(providerProbe, key, proxy);
    if (key !== sessionKey || proxy !== setup.proxy()) return { message: 'Настройки изменились. Повторите проверку.' };
    return result;
  });
  setupHandler('setup:visible', visible => {
    if (isSmoke) return;
    setupVisible = visible === true;
    layout();
  });
  setupHandler('tabs:select', id => {
    showCanvas = false;
    showWorkbench = false;
    webTabs.select(id);
  });
  setupHandler('tabs:youtube-control', allowed => {
    if (allowed !== true) stop('Включён ручной режим');
    webTabs.enableYouTube(allowed);
  });
  setupHandler('tabs:close', id => webTabs.close(id));
  setupHandler('tabs:back', () => webTabs.goBack());
  setupHandler('tabs:forward', () => webTabs.goForward());
  setupHandler('tabs:reload', () => webTabs.reload());
  setupHandler('tabs:navstate', () => {
    const state = webTabs.state();
    return { canGoBack: state.canGoBack, canGoForward: state.canGoForward, canReload: state.canReload };
  });
  setupHandler('tabs:width', width => {
    if (!Number.isInteger(width) || width < 30 || width > 60) return;
    chatPercent = width;
    writeVaultState(vault, 'ui.json', { chatPercent });
    layout();
  });
  setupHandler('tabs:fullscreen', (visible, top) => {
    const allowed = visible === true && webTabs.state().tabs.length > 0;
    webFullscreen = allowed;
    if (allowed && Number.isFinite(top)) webFullscreenTop = Math.max(0, Math.min(300, Math.round(top)));
    if (allowed) { showCanvas = false; showWorkbench = false; }
    changeTabs(webTabs.state());
  });
  const savedDialogue = readVaultState(vault, 'dialogue.json', []);
  const history = Array.isArray(savedDialogue) ? savedDialogue.slice(-4) : [];
  let current;
  let idlePending = false;
  let idleTimer;
  setupHandler('canvas:visible', visible => {
    showCanvas = visible === true;
    if (showCanvas) {
      showWorkbench = false;
      if (!canvas.screen) {
        canvas.show('timeline');
        return;
      }
    } else {
      canvas.cancelWait();
    }
    changeTabs(webTabs.state());
  });
  setupHandler('canvas:select', canvas.submit);
  setupHandler('canvas:private-complete', id => canvas.privateComplete(id));
  setupHandler('canvas:private-preview', async id => {
    if (!showCanvas || setupVisible) return { error: 'Форма закрыта.' };
    return canvas.savePrivatePreview(id, async () => {
      const { canceled, filePath } = await dialog.showSaveDialog(win, {
        title: 'Сохранить безопасное превью',
        defaultPath: 'anos-private-preview.svg',
        filters: [{ name: 'Изображение SVG', extensions: ['svg'] }],
      });
      return canceled ? undefined : filePath;
    });
  });
  setupHandler('canvas:test-form', () => canvas.show('private', 'Слепой ввод'));
  function displayWorkbench(visible, restoreCloud = true) {
    showWorkbench = visible === true;
    if (showWorkbench) {
      showCanvas = false;
    }
    workbench.send();
    changeTabs(webTabs.state());
    if (showWorkbench && restoreCloud) return workbench.restoreCloud();
  }
  setupHandler('workbench:visible', visible => displayWorkbench(visible));
  setupHandler('workbench:demo', workbench.openDemo);
  setupHandler('workbench:connect', workbench.connect);
  setupHandler('workbench:refresh', workbench.refreshFiles);
  setupHandler('workbench:select', workbench.select);
  setupHandler('workbench:prepare', workbench.prepare);
  setupHandler('workbench:publish', name => {
    const payload = workbench.publishBinding(name);
    if (!payload) return { error: 'Сначала подготовьте результат на Верстаке.' };
    gate.issue({ payload, readCurrent: () => workbench.publishBinding(name),
      card: { title: 'Выгрузка результата',
        rows: [['Файл', payload.name], ['Папка', payload.destination], ['Размер', String(payload.size) + ' байт']] },
      execute: confirmed => workbench.publish(confirmed.name),
    });
  });
  function issueTrash() {
    const payload = workbench.trashBinding();
    if (!payload) return { error: 'Выберите файлы. Для WebDAV нужна версия каждого файла в списке.' };
    const external = Boolean(payload.files);
    const rows = external ? payload.files.map(file => ['Файл', file.name]) :
      payload.names.map(name => ['Файл', name]);
    if (external) rows.push(['Папка корзины', payload.destination]);
    gate.issue({ payload, readCurrent: workbench.trashBinding,
      card: { title: external ? 'Перемещение в корзину WebDAV' : 'Перемещение в демо-корзину',
        rows, notice: external ? 'Выбранные файлы исчезнут из текущей папки. Восстановить их можно из корзины WebDAV.'
          : 'Восстановление доступно до завершения демо-сеанса.' },
      execute: workbench.moveToTrash,
    });
  }
  setupHandler('workbench:trash', issueTrash);
  setupHandler('workbench:trash-list', workbench.listTrash);
  setupHandler('workbench:restore', workbench.restore);
  setupHandler('peripheral:usb', () => usbFiles(usbInventory));
  setupHandler('peripheral:import', (volume, name) => workbench.stageExternal('usb', signal => usbRead(usbInventory, volume, name, signal)));
  setupHandler('peripheral:printers', discoverPrinters);
  setupHandler('peripheral:preview', workbench.printPreview);
  setupHandler('peripheral:printer', async uri => {
    const detected = await printerInfo(uri);
    if (!detected.pdf) return { error: 'Принтер не принимает PDF.' };
    printer = detected;
    return printer;
  });
  setupHandler('peripheral:print', () => {
    function binding() {
      const file = workbench.printBinding();
      return file && printer?.pdf && printer.accepting ? { ...file, printer: printer.uri } : null;
    }
    const payload = binding();
    if (!payload) return { error: 'Подготовьте PDF и проверьте адрес принтера.' };
    gate.issue({
      payload, readCurrent: binding,
      card: { title: 'Отправка PDF на печать',
        rows: [['Документ', payload.label], ['Принтер', printer.name], ['Адрес', payload.printer]] },
      execute: confirmed => printPDF(confirmed.printer, workbench.printBytes(confirmed.sha256), confirmed.name),
    });
  });
  setupHandler('peripheral:scan', uri => workbench.stageExternal('scan', signal => scan(uri, signal)));
  setupHandler('confirm:approve', gate.confirm);
  setupHandler('confirm:reject', gate.reject);
  setupHandler('confirm:bank-code', gate.bankCode);
  setupHandler('journal:list', () => journal);
  setupHandler('journal:demo-invoice', issueInvoice);
  setupHandler('workbench:discard', workbench.discard);
  setupHandler('workbench:cancel', workbench.cancel);
  function stop(reason) {
    current?.abort(reason);
    canvas.cancelWait();
    workbench.cancel();
    gate.cancel();
  }

  function cancelOnEscape(event, input) {
    if (input.type !== 'keyDown') return;
    const key = String(input.key || '').toLowerCase();
    if ((input.control || input.meta) && input.shift && (key === 'w' || input.code === 'KeyW')) {
      // Аварийное закрытие активного сайта: Ctrl+Shift+W.
      event.preventDefault();
      const state = webTabs.state();
      if (state.active !== undefined) {
        webTabs.close(state.active);
      } else if (webFullscreen) {
        webFullscreen = false;
        changeTabs(state);
      }
      return;
    }
    if (input.key !== 'Escape') return;
    if (webFullscreen) {
      event.preventDefault();
      webFullscreen = false;
      changeTabs(webTabs.state());
      return;
    }
    if (voiceInput.isBusy) {
      event.preventDefault();
      voiceInput.cancel();
    } else if (current) {
      event.preventDefault();
      stop('Задача остановлена');
    }
  }
  lockNavigation(win.webContents);
  win.webContents.on('before-input-event', cancelOnEscape);
  win.on('close', () => {
    clearInterval(usbTimer);
    stop('Управление остановлено');
    void setup.disconnect().catch(() => {});
    webTabs.dispose();
    workbench.dispose();
    voiceInput.dispose();
  });

  ipcMain.on('task:stop', event => {
    if (trusted(event)) stop('Задача остановлена');
  });
  async function submit(prompt, apiKey, requestID, model = modelFor(apiKey), reserve) {
    if (typeof prompt !== 'string' || !prompt.trim() || prompt.length > 2000 || current) {
      return { status: 'Запрос отклонён' };
    }
    prompt = prompt.trim();
    clearTimeout(idleTimer);
    const modelAction = !isSmoke ? modelCommand(prompt) : undefined;
    if (modelAction === '') {
      const available = models.filter(item => !item.paid || sessionKey).map(item => item.id);
      return { status: 'Модели OpenCode', text: 'Текущая модель — ' + selectedModel +
        '\nДоступные модели\n' + available.join('\n') + '\nЧтобы сменить модель, напишите /model и её имя.' };
    }
    if (modelAction !== undefined) {
      const next = selectModel(modelAction, !!sessionKey);
      if (!next) return { status: 'Модель недоступна. Список доступных моделей — /model.' };
      const nextReserve = reserveModel === next.id ? '' : reserveModel;
      writeVaultState(vault, 'provider.json', {
        key: sessionKey, model: next.id, reserve: nextReserve, limitUSD: usage.snapshot().limitUSD,
      });
      selectedModel = next.id;
      reserveModel = nextReserve;
      return { status: 'Модель переключена', model: selectedModel, provider: providerStatus() };
    }
    const site = !isSmoke ? siteCommand(prompt) : undefined;
    const videoCommand = !isSmoke ? youtubeCommand(prompt) : undefined;
    const canvasKind = !isSmoke ? canvasCommand(prompt) : undefined;
    const workbenchAction = !isSmoke ? workbenchCommand(prompt) : undefined;
    if (!isSmoke && /^(?:оплати|покажи)\s+(?:учебный|демонстрационный)\s+сч[её]т[.!]?$/iu.test(prompt)) {
      return { status: issueInvoice('office')?.error || 'Проверьте реквизиты учебного счёта.' };
    }
    if (workbenchAction) {
      await displayWorkbench(true, workbenchAction !== 'demo');
      if (workbenchAction === 'demo') {
        const reply = await workbench.openDemo();
        return { status: reply?.error || 'Демо-облако открыто' };
      }
      if (workbenchAction === 'trash-photos') {
        const refreshed = await workbench.refreshFiles();
        if (refreshed?.error) return { status: refreshed.error };
        const selected = workbench.selectPhotosForTrash();
        if (selected?.error) return { status: selected.error };
        return { status: issueTrash()?.error || 'Проверьте список файлов в открытой папке и подтвердите перенос в корзину.' };
      }
      return { status: 'Верстак открыт' };
    }
    if (canvasKind) {
      canvas.show(canvasKind, canvasKind === 'private' ? 'Слепой ввод' : undefined);
      return { status: canvasKind === 'private' ? 'Открыта тестовая форма' : 'Холст открыт' };
    }
    if (site === null && !videoCommand) return { status: 'Укажите адрес сайта, например www.debian.org.' };
    const task = new AbortController();
    current = task;
    const timeout = setTimeout(() => stop(site || videoCommand
      ? 'Страница не ответила за 25 секунд. Проверьте подключение.'
      : 'OpenCode не ответил за 15 минут. Проверьте подключение.'), site || videoCommand ? 25_000 : 900_000);
    try {
      if (videoCommand) {
        const reply = await webTabs.youtube(videoCommand.action, videoCommand.query ?? videoCommand.index, task.signal, setup.proxy());
        return { ...reply, text: reply.results?.map((row, i) => (i + 1) + '. ' + row.title).join('\n') ?? reply.text };
      }
      if (site) return await webTabs.open(site, task.signal, setup.proxy());
      if (task.signal.aborted) return { status: task.signal.reason };
      if (!isSmoke) {
        const network = await setup.check();
        if (task.signal.aborted) return { status: task.signal.reason };
        if (!network.ready) return { status: network.message };
      }
      const dialogue = history.length
        ? 'Предыдущие реплики диалога (JSON):\n' + JSON.stringify(history) + '\n\nТекущее сообщение пользователя:\n' + prompt
        : prompt;
      const context = canvas.selected ? 'Подтверждённый выбор на холсте (ID): ' + JSON.stringify(canvas.selected) +
        '\n\n' + dialogue : dialogue;
      const onText = requestID && (text => {
        if (!task.signal.aborted && !win.isDestroyed()) win.webContents.send('task:text', { requestID, text });
      });
      const proxy = setup.proxy();
      let searchedYouTube = false;
      const allowYouTube = /youtube|ютуб/iu.test(prompt);
      const allowWorkbench = /верстак|облак|webdav/iu.test(prompt);
      const stageTools = (!isSmoke || process.argv.includes('--mcp-smoke')) ? async request => {
        if (request?.action === 'canvas-show' && ['gallery', 'timeline'].includes(request.kind)) {
          return { screenId: canvas.show(request.kind, request.title, request.ids ?? undefined) };
        }
        if (request?.action === 'canvas-selection') return canvas.selection(request.id, task.signal);
        if (request?.action === 'canvas-private-status') return canvas.privateStatus();
        if (request?.action === 'cloud-selected' && allowWorkbench && showWorkbench) {
          return { selected: workbench.selected() };
        }
        if (request?.action === 'workbench-prepare' && allowWorkbench && showWorkbench) {
          return workbench.prepare(request.kind);
        }
        if (request?.action === 'youtube' && allowYouTube && !showCanvas && !showWorkbench && !setupVisible &&
            ['search', 'results', 'open-result', 'pause', 'play'].includes(request.operation)) {
          if (request.operation === 'search') {
            if (searchedYouTube) throw new Error('В этой задаче поиск уже выполнен.');
            searchedYouTube = true;
          }
          return webTabs.youtube(request.operation, request.value, task.signal, proxy);
        }
        throw new Error('Действие недоступно.');
      } : undefined;
      const attempt = async (id, key) => {
        const reply = await runAgent(context, task.signal, id, key, proxy, onText, stageTools);
        if (!isSmoke) usage.add(reply.usage, !!reply.text);
        return reply;
      };
      let actualModel = model;
      let result = await attempt(model, apiKey);
      if (result.retry && reserve && !task.signal.aborted) {
        actualModel = reserve;
        if (requestID && !win.isDestroyed()) {
          win.webContents.send('task:model', { requestID, model: actualModel, reason: result.status });
        }
        result = await attempt(actualModel, undefined);
        result.status = 'Резервная модель · ' + result.status;
      }
      if (result.text && !isSmoke) {
        history.push({ user: prompt, assistant: result.text.slice(0, 2500) });
        if (history.length > 4) history.shift();
        writeVaultState(vault, 'dialogue.json', history);
      }
      return { text: result.text, status: result.status, model: actualModel, usage: usage.snapshot() };
    } catch (error) {
      return { status: task.signal.reason || (videoCommand
        ? (error.message === 'Включите управление в активной вкладке YouTube.' ? error.message : 'Действие на YouTube не выполнено. Проверьте вкладку.')
        : 'OpenCode недоступен. Проверьте стенд и модель.') };
    } finally {
      clearTimeout(timeout);
      current = undefined;
      if (idlePending) {
        idlePending = false;
        clearTimeout(idleTimer);
        idleTimer = setTimeout(idleLock, 300_000);
      }
    }
  }
  ipcMain.handle('task:submit', async (event, prompt, requestID) => {
    if (!trusted(event) || !Number.isSafeInteger(requestID) || requestID <= 0) return { status: 'Запрос отклонён' };
    const model = selectedModel;
    const key = selectModel(model, true).paid ? sessionKey : undefined;
    const result = await submit(prompt, key, requestID, model, fallbackFor(model, reserveModel));
    return { model, usage: usage.snapshot(), ...result };
  });
  // The offline screen must not wait for an external server's eight-second deadline.
  const initialNetwork = isSmoke ? undefined : setup.initialStatus();
  // The vault-backed Electron profile is persistent across A/B generations.
  // Chromium can keep an old compiled-script cache for file:// resources;
  // clear it so every new generation runs its own renderer code.  This was
  // the v95 case: the new PIN gate loaded, but the main window kept the old
  // renderer (no i18n / old native USB dialog).
  try {
    await win.webContents.session.clearCodeCaches({});
    await win.webContents.session.clearCache();
  } catch {}
  await win.loadFile(join(__dirname, 'index.html'), {
    query: initialNetwork ? { network: JSON.stringify(initialNetwork) } : {},
  });
  // Show the connection screen before the main window finishes loading.
  await win.webContents.executeJavaScript('Promise.race([new Promise(resolve => requestAnimationFrame(() => requestAnimationFrame(resolve))), new Promise(resolve => setTimeout(resolve, 200))])');
  if (!isSmoke) void restoreSavedTabs().catch(() => {});
  if (!isSmoke || process.argv.includes('--video-smoke')) {
    checkHardwareVideo(win.webContents).then(result => {
      writeFileSync(join(process.env.RUNTIME_DIRECTORY || runtime, 'video-check.json'), JSON.stringify(result, null, 2), { mode: 0o600 });
      finishVideoCheck(result);
    }).catch(() => finishVideoCheck({ status: 'unknown', reason: 'report-failed' }));
  } else {
    finishVideoCheck({ status: 'unknown', reason: 'smoke-test' });
  }
  if (process.argv.includes('--video-smoke')) {
    const result = await videoCheck;
    console.log('ANOS_VIDEO_CHECK ' + JSON.stringify(result));
    if (result.status !== 'hardware') throw new Error('Аппаратное H.264 не подтверждено');
    app.quit();
  } else if (process.argv.includes('--smoke')) {
    const leftover = await win.webContents.executeJavaScript(
      "Boolean(document.getElementById('catalog'))");
    if (leftover) throw new Error('Тестовый каталог ещё присутствует');
    console.log('ANOS_SMOKE_OK — окно загружено, тестовый каталог удалён');
    app.quit();
  } else if (process.argv.includes('--mcp-smoke')) {
    const reply = await submit('MCP readiness check');
    if (reply.text !== 'MCP_READY') throw new Error(reply.status);
    console.log('ANOS_MCP_SMOKE_OK — OpenCode подключил browser, canvas, cloud и workbench');
    app.quit();
  } else if (process.argv.includes('--agent-smoke')) {
    let apiKey;
    if (process.argv.includes('--opencode-key-stdin')) {
      if (process.stdin.isTTY) throw new Error('Для ввода ключа запустите lab/run-agent-smoke.sh');
      apiKey = readFileSync(0, 'utf8').trim();
      if (!apiKey || /\s/.test(apiKey)) throw new Error('Ключ OpenCode отсутствует или имеет неверный формат');
      console.log('ANOS_KEY_RECEIVED');
    }
    const reply = await submit('Ответь одним словом: готов.', apiKey);
    if (!reply.text) throw new Error(reply.status);
    console.log('ANOS_AGENT_SMOKE_OK — OpenCode ответил');
    app.quit();
  }
}).catch(error => {
  console.error(error.message);
  app.exit(1);
});

app.on('window-all-closed', () => app.quit());
app.on('will-quit', () => rmSync(runtime, { recursive: true, force: true }));
