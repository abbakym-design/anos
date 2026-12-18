'use strict';
// Load the real shell in an isolated runtime and type only synthetic text.
const { app } = require('electron');
const { readFileSync, writeFileSync } = require('node:fs');
const { join } = require('node:path');
const directory = process.env.RUNTIME_DIRECTORY;
if (!directory || !process.env.ANOS_SHELL_ENTRY) throw new Error('RUNTIME_DIRECTORY and ANOS_SHELL_ENTRY required');
const memory = () => {
  const entries = Object.fromEntries(readFileSync('/proc/meminfo', 'utf8').split('\n').filter(Boolean).map(line => [line.split(':')[0], Number(line.match(/\d+/)[0])]));
  return { totalKiB: entries.MemTotal, usedKiB: entries.MemTotal - entries.MemAvailable };
};
const watchdog = setTimeout(() => app.exit(1), 30000);
app.once('browser-window-created', (_event, win) => {
  const contents = win.webContents;
  contents.once('did-finish-load', () => setTimeout(async () => {
    const report = { scope: 'Real AI Shell synthetic input to two animation frames; excludes physical keyboard/display latency; no model request', memoryBefore: memory() };
    try {
      // The first-run video check temporarily owns this contents' CDP session.
      report.videoCheck = await contents.executeJavaScript('window.shell.videoStatus()');
      if (process.argv.includes('--expect-auto')) {
        const deadline = Date.now() + 18000;
        do {
          report.autoChat = await contents.executeJavaScript('document.querySelector("#setup").hidden && !document.querySelector("form").hidden && !document.querySelector("button[type=submit]").disabled && document.querySelector("#prompt").getClientRects().length > 0');
          if (!report.autoChat) await new Promise(resolve => setTimeout(resolve, 200));
        } while (!report.autoChat && Date.now() < deadline);
        if (!report.autoChat) throw new Error('Automatic chat entry not observed');
      } else {
        await contents.executeJavaScript('document.querySelector("#close-setup").click()');
      }
      await contents.executeJavaScript('document.querySelector("#prompt").focus()');
      contents.debugger.attach('1.3');
      report.inputToPaintMs = [];
      for (let index = 0; index < 30; index++) {
        await contents.executeJavaScript('window.__anosInputSample = new Promise(resolve => document.querySelector("#prompt").addEventListener("input", () => { const start = performance.now(); requestAnimationFrame(() => requestAnimationFrame(() => resolve(performance.now()-start))); }, {once:true})) ; void 0');
        await contents.debugger.sendCommand('Input.insertText', { text: 'a' });
        report.inputToPaintMs.push(await contents.executeJavaScript('window.__anosInputSample'));
      }
      report.memoryAfter = memory();
      report.characters = await contents.executeJavaScript('document.querySelector("#prompt").value.length');
      const gpu = await app.getGPUInfo('complete');
      report.gpu = Object.fromEntries(['glRenderer', 'glVendor', 'glVersion', 'driverVendor', 'driverVersion'].map(name => [name, gpu.auxAttributes?.[name] ?? null]));
    } catch (error) { report.error = error.message; }
    writeFileSync(join(directory, 'shell-performance.json'), JSON.stringify(report, null, 2), {mode:0o600});
    clearTimeout(watchdog);
    app.quit();
  }, 250));
});
require(process.env.ANOS_SHELL_ENTRY);
