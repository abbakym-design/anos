#!/usr/bin/env node
// NF-3 на Acer: 30 синтетических вводов через CDP Input.insertText, замер input→2 rAF.
import { writeFileSync } from 'node:fs';

const CDP = process.env.CDP_URL || 'http://127.0.0.1:9222';
const list = await (await fetch(`${CDP}/json/list`)).json();
const page = list.find(t => t.url.includes('/apps/ai-shell/index.html'));
if (!page) throw new Error('нет target ai-shell/index.html');

const ws = new WebSocket(page.webSocketDebuggerUrl);
await new Promise((res, rej) => { ws.addEventListener('open', res, { once: true }); ws.addEventListener('error', rej, { once: true }); });
let seq = 0; const pending = new Map();
ws.addEventListener('message', ev => { const m = JSON.parse(ev.data); const r = pending.get(m.id); if (r) { pending.delete(m.id); r(m); } });
const send = (method, params = {}) => new Promise(resolve => { const id = ++seq; pending.set(id, resolve); ws.send(JSON.stringify({ id, method, params })); });
async function evaluate(expression) {
  const r = await send('Runtime.evaluate', { expression, awaitPromise: true, returnByValue: true });
  if (r.result?.exceptionDetails) throw new Error(JSON.stringify(r.result.exceptionDetails).slice(0, 300));
  return r.result?.result?.value;
}

await evaluate('document.querySelector("#prompt").focus(); document.querySelector("#prompt").value = ""; true');
const samples = [];
for (let i = 0; i < 30; i++) {
  await evaluate('window.__anosInputSample = new Promise(resolve => document.querySelector("#prompt").addEventListener("input", () => { const start = performance.now(); requestAnimationFrame(() => requestAnimationFrame(() => resolve(performance.now() - start))); }, {once:true})); void 0');
  await send('Input.insertText', { text: 'a' });
  samples.push(await evaluate('window.__anosInputSample'));
}
const length = await evaluate('document.querySelector("#prompt").value.length');
await evaluate('document.querySelector("#prompt").value = ""; document.querySelector("#prompt").dispatchEvent(new Event("input", {bubbles:true})); true');
const sorted = [...samples].sort((a, b) => a - b);
const report = { samples, min: sorted[0], median: sorted[Math.floor(sorted.length / 2)], p95: sorted[Math.ceil(sorted.length * 0.95) - 1], max: Math.max(...samples), charactersTyped: length };
console.log(JSON.stringify(report, null, 2));
writeFileSync(new URL('./.acer-nf3-last.json', import.meta.url), JSON.stringify(report));
ws.close();
