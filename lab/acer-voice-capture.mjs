#!/usr/bin/env node
// Trigger voice recording in the shell via CDP, play a WAV on the Acer speakers
// while the 6 s capture is active, then wait for recognized text in #prompt.
// usage: node lab/acer-voice-capture.mjs <wav-name-on-device> [timeout-sec]
import { spawn } from 'node:child_process';

const [wav, timeoutArg] = process.argv.slice(2);
const timeout = Number(timeoutArg || 120);
const list = await (await fetch('http://127.0.0.1:9222/json/list')).json();
const page = list.find(t => t.url.includes('/apps/ai-shell/index.html'));
if (!page) {
  console.error('shell page not found');
  process.exit(1);
}
const ws = new WebSocket(page.webSocketDebuggerUrl);
await new Promise(r => ws.addEventListener('open', r, { once: true }));
let id = 0;
const pending = new Map();
ws.addEventListener('message', event => {
  const message = JSON.parse(event.data);
  const callback = pending.get(message.id);
  if (callback) {
    pending.delete(message.id);
    callback(message);
  }
});
const evaluate = expression => new Promise(resolve => {
  const currentId = ++id;
  pending.set(currentId, message => resolve(message.result?.result?.value));
  ws.send(JSON.stringify({
    id: currentId, method: 'Runtime.evaluate',
    params: { expression, returnByValue: true, awaitPromise: true },
  }));
});
const sleep = ms => new Promise(r => setTimeout(r, ms));

const initial = await evaluate(`({
  prompt: document.querySelector('#prompt').value,
  status: document.querySelector('#voice-status').textContent,
  disabled: document.querySelector('#voice-record').disabled,
  lang: document.querySelector('#voice-language').value,
})`);
console.log('initial', JSON.stringify(initial));
if (initial.prompt.trim()) {
  console.log('prompt not empty — abort');
  process.exit(2);
}
await evaluate(`(() => {
  const select = document.querySelector('#voice-language');
  if (select.value !== 'ru') {
    select.value = 'ru';
    select.dispatchEvent(new Event('change', { bubbles: true }));
  }
  document.querySelector('#voice-record').click();
  return true;
})()`);
const start = Date.now();
let played = false;
while (Date.now() - start < timeout * 1000) {
  const state = await evaluate(`({
    status: document.querySelector('#voice-status').textContent,
    recording: document.querySelector('#voice-status').classList.contains('recording'),
    prompt: document.querySelector('#prompt').value,
    busy: document.querySelector('#voice-record').disabled,
  })`);
  if (!played && state.recording) {
    played = true;
    console.log('recording started at', ((Date.now() - start) / 1000).toFixed(1), 's; play', wav);
    spawn('lab/acer-ssh.sh', ['ffplay -nodisp -autoexit -loglevel error /tmp/' + wav],
      { stdio: 'inherit' });
  }
  if (state.prompt && state.prompt.trim()) {
    console.log('recognized:', JSON.stringify(state.prompt));
    console.log('status:', state.status);
    ws.close();
    process.exit(0);
  }
  await sleep(200);
}
console.log('timeout; status:', JSON.stringify(await evaluate(
  `document.querySelector('#voice-status').textContent`)));
ws.close();
process.exit(1);
