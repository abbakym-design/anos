'use strict';
// Stage 0 laboratory window. No credentials, model requests, or speech logs.
const { app, BrowserWindow, WebContentsView, ipcMain, session } = require('electron');
const fs = require('node:fs');
const path = require('node:path');
const http = require('node:http');
const net = require('node:net');
const { spawn, execFileSync } = require('node:child_process');
const { once } = require('node:events');
const { pathToFileURL } = require('node:url');
const { setTimeout: delay } = require('node:timers/promises');
const { createBrowserControl } = require('/opt/anos/apps/ai-shell/browser.cjs');
const { startOpenCodeServer } = require('/opt/anos/apps/ai-shell/opencode-server.cjs');
const work = process.env.ANOS_VOICE_WORK;
if (work !== '/run/anos-stage0-voice') throw new Error('Dedicated voice runtime required');
app.setPath('userData', path.join(work, 'profile'));
const report = { version: 1, scope: 'OS plus one laboratory Electron shell replacing the normal kiosk temporarily; real resident multilingual base STT, real OpenCode/MCP, local H264. No cloud model request. Not integrated product voice acceptance.', synthetic: [], live: [], decoder: {}, newPaidModelRequests: 0 };
const controller = new AbortController();
const manualOnly = process.argv.includes('--manual-only');
const uiSmoke = process.argv.includes('--ui-smoke');
const automated = process.argv.includes('--automated-only');
report.mode = automated ? 'automated-only' : uiSmoke ? 'ui-smoke-no-microphone' : manualOnly ? 'manual-only' : 'automated-and-manual';
let win, browser, toolServer, agent, recorder, active, interval, stage = 'starting', lastRating;
function memory() {
  const d = Object.fromEntries(fs.readFileSync('/proc/meminfo', 'utf8').trim().split('\n').map(l => [l.split(':')[0], Number(l.match(/\d+/)[0])]));
  return { totalKiB: d.MemTotal, usedKiB: d.MemTotal - d.MemAvailable, swapUsedKiB: d.SwapTotal - d.SwapFree };
}
function save() { fs.writeFileSync(path.join(work, 'result.json'), JSON.stringify(report, null, 2), { mode: 0o600 }); }
function status(data) { if (win && !win.isDestroyed()) win.webContents.send('voice:status', data); }
function request(route, payload, signal) {
  return new Promise((resolve, reject) => {
    const req = http.request({ socketPath: path.join(work, 'whisper.sock'), path: route, method: payload ? 'POST' : 'GET', headers: payload?.headers, signal }, res => {
      let body = '';
      res.setEncoding('utf8');
      res.on('data', chunk => { body += chunk; if (body.length > 200000) req.destroy(new Error('Oversized response')); });
      res.once('end', () => {
        try { if (res.statusCode !== 200) throw new Error('STT failed'); resolve(JSON.parse(body)); }
        catch { reject(new Error('STT response failed')); }
      });
      res.once('error', reject);
    });
    req.once('error', reject); req.setTimeout(120000, () => req.destroy(new Error('STT timed out')));
    req.end(payload?.body);
  });
}
function wav(pcm) {
  const h = Buffer.alloc(44); h.write('RIFF'); h.writeUInt32LE(pcm.length + 36, 4); h.write('WAVEfmt ', 8);
  h.writeUInt32LE(16, 16); h.writeUInt16LE(1, 20); h.writeUInt16LE(1, 22); h.writeUInt32LE(16000, 24);
  h.writeUInt32LE(32000, 28); h.writeUInt16LE(2, 32); h.writeUInt16LE(16, 34); h.write('data', 36); h.writeUInt32LE(pcm.length, 40);
  return Buffer.concat([h, pcm]);
}
async function transcribe(audio, language, signal) {
  const boundary = 'ANOSVoiceBoundary';
  const fields = { language, translate: 'false', detect_language: 'false', response_format: 'verbose_json', no_language_probabilities: 'true', temperature: '0', temperature_inc: '0', best_of: '1', beam_size: '1', max_context: '0' };
  const parts = Object.entries(fields).map(([k, v]) => Buffer.from(`--${boundary}\r\nContent-Disposition: form-data; name="${k}"\r\n\r\n${v}\r\n`));
  parts.push(Buffer.from(`--${boundary}\r\nContent-Disposition: form-data; name="file"; filename="speech.wav"\r\nContent-Type: audio/wav\r\n\r\n`), audio, Buffer.from(`\r\n--${boundary}--\r\n`));
  const body = Buffer.concat(parts);
  const result = await request('/inference', { body, headers: { 'Content-Type': `multipart/form-data; boundary=${boundary}`, 'Content-Length': body.length } }, signal);
  if (result.task !== 'transcribe') throw new Error('Transcription required');
  const languageName = String(result.language || '').toLowerCase();
  const detectedLanguage = { english: 'en', russian: 'ru' }[languageName] || (/^[a-z]{2,3}$/.test(languageName) ? languageName : undefined);
  return { text: typeof result.text === 'string' ? result.text.trim().slice(0, 3000) : '', detectedLanguage, task: result.task };
}
async function capture(signal) {
  const mixer = args => execFileSync('/opt/anos/voice/bin/amixer', ['-c', 'PCH', ...args], { encoding: 'utf8', timeout: 3000, stdio: ['ignore', 'pipe', 'ignore'] });
  const original = ['Capture Source', 'Capture Volume', 'Capture Switch'].map(name => {
    const values = mixer(['cget', 'name=' + name]).match(/^\s*: values=((?:on|off|\d+)(?:,(?:on|off|\d+))*)\s*$/m)?.[1];
    if (!values) throw new Error('Cannot read capture controls');
    return { name, values };
  });
  fs.writeFileSync(path.join(work, 'mixer-before.json'), JSON.stringify(original), { mode: 0o600 });
  let child, timeout;
  try {
  mixer(['sset', 'Internal Mic', 'cap']); mixer(['sset', 'Capture', '75%', 'cap']);
  signal.throwIfAborted();
  child = spawn('/opt/anos/voice/bin/arecord', ['-q', '-D', 'plughw:CARD=PCH,DEV=0', '-t', 'raw', '-f', 'S16_LE', '-r', '16000', '-c', '1', '-d', '6'], { stdio: ['ignore', 'pipe', 'ignore'], signal });
  recorder = child; const chunks = []; let bytes = 0, sum = 0, samples = 0, peak = 0;
  child.stdout.on('data', chunk => {
    bytes += chunk.length; if (bytes > 32000 * 7) { child.kill(); return; }
    chunks.push(chunk);
    let local = 0;
    for (let i = 0; i + 1 < chunk.length; i += 2) { const n = chunk.readInt16LE(i) / 32768; sum += n * n; samples++; peak = Math.max(peak, Math.abs(n)); local = Math.max(local, Math.abs(n)); }
    status({ status: '● Идёт запись. Говорите…', recording: true, level: Math.min(100, local * 180) });
  });
  timeout = setTimeout(() => child.kill('SIGKILL'), 9000);
    const [code] = await once(child, 'close'); signal.throwIfAborted();
    if (code !== 0 || bytes < 32000) throw new Error('Capture failed');
    return { audio: wav(Buffer.concat(chunks)), rms: Math.sqrt(sum / Math.max(1, samples)), peak, seconds: bytes / 32000 };
  } finally {
    clearTimeout(timeout); recorder = undefined;
    if (child && child.exitCode === null && child.signalCode === null) child.kill('SIGKILL');
    let restored = true;
    for (const { name, values } of original) { try { mixer(['cset', 'name=' + name, values]); } catch { restored = false; } }
    if (restored) fs.rmSync(path.join(work, 'mixer-before.json'), { force: true });
  }
}
function cancel() { active?.abort(); recorder?.kill('SIGKILL'); }
async function sampleVideo() {
  return win.webContents.executeJavaScript('(() => {const v=document.querySelector("video"),q=v.getVideoPlaybackQuality();return {frames:q.totalVideoFrames,dropped:q.droppedVideoFrames,width:v.videoWidth,height:v.videoHeight,paused:v.paused};})()');
}
app.whenReady().then(async () => {
  win = new BrowserWindow({ width: 1400, height: 900, autoHideMenuBar: true, webPreferences: { sandbox: true, contextIsolation: true, nodeIntegration: false, backgroundThrottling: false, preload: path.join(__dirname, 'voice-check-preload.cjs') } });
  win.setMenu(null);
  const fixture = '/opt/anos/tests/fixtures/catalog.html';
  const restricted = session.fromPartition('anos-voice-catalog');
  restricted.setPermissionRequestHandler((_w, _p, cb) => cb(false)); restricted.setPermissionCheckHandler(() => false);
  const view = new WebContentsView({ webPreferences: { sandbox: true, contextIsolation: true, nodeIntegration: false, session: restricted } });
  win.contentView.addChildView(view);
  function layout() { const [w, h] = win.getContentSize(); view.setBounds({ x: Math.floor(w * .64), y: 0, width: Math.ceil(w * .36), height: h }); }
  win.on('resize', layout); layout();
  for (const contents of [win.webContents, view.webContents]) {
    contents.setWindowOpenHandler(() => ({ action: 'deny' }));
    for (const event of ['will-navigate', 'will-frame-navigate', 'will-redirect']) contents.on(event, e => e.preventDefault());
    contents.on('before-input-event', (_e, input) => { if (input.key === 'Escape') cancel(); });
  }
  const trusted = e => e.sender === win.webContents && e.senderFrame === win.webContents.mainFrame;
  ipcMain.on('voice:cancel', e => { if (trusted(e)) cancel(); });
  ipcMain.on('voice:finish', e => { if (trusted(e)) app.quit(); });
  ipcMain.handle('voice:acknowledge', (e, data) => {
    if (!trusted(e) || !data || !Number.isInteger(data.id) || !Number.isInteger(data.assignedCharacters) || data.assignedCharacters < 0 || data.assignedCharacters > 3000 || typeof data.animationFramesObserved !== 'boolean') return false;
    const row = report.live.find(item => item.id === data.id);
    if (!row || row.recognizedCharacters !== data.assignedCharacters) return false;
    row.rendererAssignedCharacters = data.assignedCharacters;
    row.rendererAnimationFramesObserved = data.animationFramesObserved;
    save(); return true;
  });
  ipcMain.handle('voice:rate', (e, correct) => { if (trusted(e) && typeof correct === 'boolean' && lastRating) { lastRating.userRatedCorrect = correct; lastRating = undefined; save(); return true; } return false; });
  ipcMain.handle('voice:record', async (e, language) => {
    if (!trusted(e) || stage !== 'live' || active || !['ru', 'en', 'auto'].includes(language)) return { status: 'Дождитесь готовности проверки.' };
    active = new AbortController(); const signal = active.signal; lastRating = undefined;
    const row = { id: report.live.length + 1, language, startedUTC: new Date().toISOString() }; report.live.push(row);
    try {
      if (uiSmoke && row.id === 3) { row.syntheticEmptyResult = true; return { id: row.id, text: '', status: 'Тест пустого ответа: расшифровка не получена.' }; }
      status({ status: uiSmoke ? 'Автоматическая проверка. Микрофон выключен.' : '● Идёт запись. Говорите…', recording: !uiSmoke, level: 0 });
      const clip = uiSmoke ? { audio: fs.readFileSync(path.join(work, 'fixtures', row.id === 1 ? 'en-open.wav' : 'ru-open.wav')), rms: 1, peak: 1 } : await capture(signal);
      Object.assign(row, uiSmoke ? { syntheticCapture: true } : { audioSeconds: clip.seconds, rms: clip.rms, peak: clip.peak });
      status({ status: 'Микрофон выключен. Распознаю на Acer…', recording: false, level: 0 });
      if (clip.rms < .003) { row.noSpeechLevel = true; return { status: 'Слишком тихо. Подойдите ближе к микрофону и повторите.' }; }
      const start = performance.now(); const { text, detectedLanguage, task } = await transcribe(clip.audio, language, signal);
      Object.assign(row, { inferenceSeconds: (performance.now() - start) / 1000, recognizedCharacters: text.length, detectedLanguage, task });
      lastRating = text ? row : undefined;
      return { id: row.id, text, detectedLanguage, status: text ? 'Готово. Проверьте текст и оцените результат.' : 'Речь не распознана. Можно повторить.' };
    } catch { row.cancelled = signal.aborted; row.failed = !signal.aborted; return { status: signal.aborted ? 'Отменено. Микрофон выключен.' : 'Не удалось записать или распознать речь. Проверьте микрофон.' }; }
    finally { active = undefined; status({ recording: false, level: 0 }); save(); }
  });
  await win.loadFile(path.join(__dirname, 'voice-check.html')); await view.webContents.loadFile(fixture);
  browser = createBrowserControl(view.webContents, pathToFileURL(fixture).href); const token = browser.begin();
  const socket = path.join(work, 'browser.sock');
  toolServer = net.createServer(connection => {
    let input = ''; connection.setTimeout(5000, () => connection.destroy()); connection.on('error', () => connection.destroy());
    connection.on('data', chunk => {
      input += chunk; if (input.length > 1024) return connection.destroy();
      if (!input.includes('\n')) return; connection.pause();
      Promise.resolve().then(() => browser.perform(token, JSON.parse(input.split('\n')[0]))).then(result => connection.end(JSON.stringify({ result }) + '\n'), () => connection.end('{"error":"Rejected"}\n'));
    });
  }).listen(socket); await once(toolServer, 'listening');
  const config = JSON.parse(fs.readFileSync('/opt/anos/agent/opencode/opencode.json', 'utf8'));
  config.mcp = { servers: { anos_browser: { type: 'local', command: ['env', '-u', 'OPENCODE_PASSWORD', '-u', 'OPENCODE_API_KEY', '/opt/anos/bin/anos-python', '/opt/anos/services/mcp/browser/server.py'], environment: { ANOS_BROWSER_SOCKET: socket }, codemode: false, protocol: 'legacy' } } };
  fs.mkdirSync(path.join(work, 'config/opencode'), { recursive: true }); fs.writeFileSync(path.join(work, 'config/opencode/opencode.json'), JSON.stringify(config), { mode: 0o600 });
  agent = await startOpenCodeServer({ executable: '/opt/anos/bin/opencode', cwd: work, env: { PATH: '/usr/bin:/bin', LANG: 'C.UTF-8', HOME: work, XDG_CONFIG_HOME: path.join(work, 'config'), XDG_STATE_HOME: path.join(work, 'state'), XDG_DATA_HOME: path.join(work, 'data'), XDG_CACHE_HOME: path.join(work, 'cache'), TMPDIR: work }, signal: controller.signal });
  report.mcpReady = true; await request('/health'); report.sttReady = true;
  interval = setInterval(() => {
    const m = memory(); report.peakSystemUsedKiB = Math.max(report.peakSystemUsedKiB || 0, m.usedKiB);
    if (stage === 'idle') { report.idleSamples ??= []; report.idleSamples.push(m); }
    if (stage === 'load') report.loadPeakUsedKiB = Math.max(report.loadPeakUsedKiB || 0, m.usedKiB);
    status({ memory: `Занято памяти: ${(m.usedKiB / 1024 ** 2).toFixed(2)} ГиБ · 4 ГиБ + zram` }); save();
  }, 250);
  if (!manualOnly && !uiSmoke) {
  status({ modules: 'OpenCode подключён. Проверяю распознавание на тестовых записях…', ready: false });
  for (const [file, language, expected] of [['ru-open', 'ru', 'Открой браузер и найди прогноз погоды.'], ['en-open', 'en', 'Open the browser and find the weather forecast.'], ['mixed-open', 'ru', 'Открой YouTube и найди музыку.']]) {
    const start = performance.now(), audio = fs.readFileSync(path.join(work, 'fixtures', file + '.wav'));
    const { text } = await transcribe(audio, language, controller.signal);
    report.synthetic.push({ file, language, expected, recognized: text, inferenceSeconds: (performance.now() - start) / 1000 }); save();
  }
  stage = 'idle'; status({ modules: 'Измеряю простой с загруженными голосом и OpenCode…', ready: false }); await delay(8000);
  report.idlePeakUsedKiB = Math.max(...report.idleSamples.map(m => m.usedKiB)); report.idleLimitBytes = 1600000000; report.idleWithinLimit = report.idlePeakUsedKiB * 1024 <= report.idleLimitBytes;
  }
  win.webContents.debugger.attach('1.3'); win.webContents.debugger.on('message', (_e, method, params) => { if (method === 'Media.playerPropertiesChanged') for (const { name, value } of params.properties || []) if (['kVideoDecoderName', 'kIsPlatformVideoDecoder'].includes(name)) report.decoder[name] = value; });
  await win.webContents.debugger.sendCommand('Media.enable');
  stage = 'load'; await win.webContents.executeJavaScript('document.querySelector("video").play()'); await delay(1500);
  report.videoBeforeVoice = await sampleVideo();
  if (!manualOnly && !uiSmoke) {
  const start = performance.now(); await transcribe(fs.readFileSync(path.join(work, 'fixtures/ru-open.wav')), 'ru', controller.signal);
  report.voiceDuringVideoSeconds = (performance.now() - start) / 1000; await delay(2000); report.videoAfterVoice = await sampleVideo();
  report.videoAdvancedDuringVoice = report.videoAfterVoice.frames > report.videoBeforeVoice.frames;
  report.hardwareVideo = report.decoder.kIsPlatformVideoDecoder === 'true'; report.loadLimitBytes = 3600000000; report.loadWithinLimit = report.loadPeakUsedKiB * 1024 <= report.loadLimitBytes;
  }
  if (automated) {
    const initial = await browser.perform(token, { action: 'catalog' });
    const selected = await browser.perform(token, { action: 'select', item: 'luna' });
    report.localCdpSelection = initial.entries.length === 3 && initial.selected === null && selected.selected === 'luna';
    browser.stop();
    try { await browser.perform(token, { action: 'catalog' }); }
    catch (error) { report.controlRevoked = error.message === 'Управление остановлено'; }
    report.automatedPassed = Boolean(report.localCdpSelection && report.controlRevoked &&
      report.sttReady && report.mcpReady && report.hardwareVideo && report.videoAdvancedDuringVoice &&
      report.idleWithinLimit && report.loadWithinLimit && !report.live.length);
    save();
    app.quit();
    return;
  }
  stage = 'live'; report.manualReady = !uiSmoke; save();
  status({ modules: uiSmoke ? 'Автоматическая проверка вывода текста. Микрофон выключен.' : 'Готово: локальный голос + OpenCode + видео. Можно записывать фразы.', ready: true, status: 'Микрофон выключен' });
  if (uiSmoke) {
    report.uiChecks = [];
    for (let id = 1; id <= 3; id++) {
      await win.webContents.executeJavaScript('document.querySelector("#record").click()');
      const deadline = Date.now() + 90000;
      let state;
      do {
        await delay(200);
        state = await win.webContents.executeJavaScript('({ready:!document.querySelector("#record").disabled,characters:document.querySelector("#text").value.length,english:/^Open the browser/i.test(document.querySelector("#text").value),resultState:document.querySelector("#result-state").textContent,language:document.querySelector("#language").value})');
      } while (!state.ready && Date.now() < deadline);
      const row = report.live.find(item => item.id === id);
      const passed = state.ready && state.language === 'auto' && (id === 3 ? state.resultState.includes('остался предыдущий текст') && state.characters === report.live[1].recognizedCharacters : row?.rendererAssignedCharacters > 0 && row.rendererAssignedCharacters === state.characters && row.detectedLanguage === (id === 1 ? 'en' : 'ru') && (id !== 1 || state.english));
      report.uiChecks.push({ id, passed, ...state }); save();
      if (!passed) throw new Error('Voice UI smoke failed');
      if (id < 3) fs.writeFileSync(path.join(work, 'ui-smoke-' + id + '.png'), (await win.webContents.capturePage()).toPNG(), { mode: 0o600 });
    }
    report.uiSmokePassed = true; save(); app.quit(); return;
  }
  await win.webContents.executeJavaScript('new Promise(resolve => requestAnimationFrame(() => requestAnimationFrame(resolve)))');
  fs.writeFileSync(path.join(work, 'preview.png'), (await win.webContents.capturePage()).toPNG(), { mode: 0o600 });
  fs.writeFileSync(path.join(work, 'ready'), 'ready\n', { mode: 0o600 });
  setTimeout(() => app.quit(), 30 * 60 * 1000).unref();
}).catch(() => { report.error = 'Laboratory setup failed'; save(); app.quit(); });
app.on('window-all-closed', () => app.quit());
app.on('will-quit', () => { cancel(); controller.abort(); agent?.stop(); browser?.stop(); toolServer?.close(); clearInterval(interval); report.finishedUTC = new Date().toISOString(); save(); });
