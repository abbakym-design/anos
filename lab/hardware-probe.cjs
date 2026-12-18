'use strict';
const { app, BrowserWindow } = require('electron');
const { readFileSync, writeFileSync, mkdirSync } = require('node:fs');
const { join } = require('node:path');
const { performance } = require('node:perf_hooks');

const work = process.env.ANOS_PROBE_WORK;
if (!work) throw new Error('ANOS_PROBE_WORK required');
mkdirSync(join(work, 'profile'), { recursive: true, mode: 0o700 });
app.setPath('userData', join(work, 'profile'));
const report = { scope: 'Separate local Electron window alongside AI Shell; not full NF-3 or minimum-RAM acceptance', decoder: {} };
const watchdog = setTimeout(() => {
  writeFileSync(join(work, 'result.json'), JSON.stringify({ ...report, error: 'Probe exceeded 40 seconds' }), { mode: 0o600 });
  app.exit(1);
}, 40000);
const memory = () => {
  const values = Object.fromEntries(readFileSync('/proc/meminfo', 'utf8').trim().split('\n').map(line => [line.split(':')[0], Number(line.match(/\d+/)[0])]));
  return { totalKiB: values.MemTotal, availableKiB: values.MemAvailable, usedKiB: values.MemTotal - values.MemAvailable };
};
app.whenReady().then(async () => {
  report.phase = 'window';
  const win = new BrowserWindow({ width: 1200, height: 850, autoHideMenuBar: true, webPreferences: { sandbox: true, nodeIntegration: false, contextIsolation: true, backgroundThrottling: false } });
  win.setMenu(null);
  report.memoryBeforeVideo = memory();
  const contents = win.webContents;
  report.phase = 'load';
  await win.loadFile(join(__dirname, 'fixtures/hardware.html'));
  contents.debugger.attach('1.3');
  contents.debugger.on('message', (_event, method, params) => {
    if (method !== 'Media.playerPropertiesChanged') return;
    for (const property of params.properties || []) {
      if (/decoder|platform|resolution|codec|video.?tracks/i.test(property.name)) report.decoder[property.name] = property.value;
    }
  });
  await contents.debugger.sendCommand('Media.enable');
  report.phase = 'play';
  await contents.executeJavaScript('document.querySelector("#video").play()', true);
  report.inputRoundTripMs = [];
  report.phase = 'input';
  await contents.executeJavaScript('document.querySelector("#input").focus()');
  for (let i = 0; i < 10; i++) {
    const start = performance.now();
    await contents.debugger.sendCommand('Input.insertText', { text: 'a' });
    const painted = await contents.executeJavaScript('Promise.race([new Promise(resolve => requestAnimationFrame(() => requestAnimationFrame(() => resolve(true)))),new Promise(resolve => setTimeout(() => resolve(false),500))])');
    if (!painted) { report.inputPaintTimedOut = true; break; }
    report.inputRoundTripMs.push(performance.now() - start);
  }
  await new Promise(resolve => setTimeout(resolve, 8000));
  report.phase = 'sample';
  report.video = await contents.executeJavaScript('(() => { const v=document.querySelector("#video"),q=v.getVideoPlaybackQuality(); return {readyState:v.readyState,currentTime:v.currentTime,paused:v.paused,error:v.error?.code || null,totalFrames:q.totalVideoFrames,droppedFrames:q.droppedVideoFrames,width:v.videoWidth,height:v.videoHeight}; })()');
  report.memoryVideo = memory();
  report.gpuFeatures = app.getGPUFeatureStatus();
  report.gpuInfo = await app.getGPUInfo('basic');
  report.hardwareDecoderObserved = /vaapi|v4l2|VDAVideoDecoder|GpuVideoDecoder/i.test(JSON.stringify(report.decoder)) && !/"kIsPlatformVideoDecoder":"false"/.test(JSON.stringify(report.decoder));
  writeFileSync(join(work, 'result.json'), JSON.stringify(report, null, 2), { mode: 0o600 });
  clearTimeout(watchdog);
  console.log('ANOS_HARDWARE_PROBE_OK');
  app.quit();
}).catch(error => {
  clearTimeout(watchdog);
  writeFileSync(join(work, 'result.json'), JSON.stringify({ ...report, error: String(error.message) }), { mode: 0o600 });
  app.exit(1);
});
