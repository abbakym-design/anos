#!/usr/bin/env node
// Evaluate JS in a CDP target whose URL contains a substring.
// usage: node lab/acer-page-eval.mjs <url-substring> "<js>"
const [needle, ...rest] = process.argv.slice(2);
const expression = rest.join(' ');
const list = await (await fetch('http://127.0.0.1:9222/json/list')).json();
const page = list.find(t => t.url.includes(needle));
if (!page) {
  console.log('цель не найдена:', needle);
  console.log(list.map(t => t.url).join('\n'));
  process.exit(1);
}
const ws = new WebSocket(page.webSocketDebuggerUrl);
await new Promise(r => ws.addEventListener('open', r, { once: true }));
const id = 1;
const reply = await new Promise(resolve => {
  ws.addEventListener('message', event => {
    const message = JSON.parse(event.data);
    if (message.id === id) resolve(message);
  });
  ws.send(JSON.stringify({
    id, method: 'Runtime.evaluate',
    params: { expression, returnByValue: true, awaitPromise: true },
  }));
});
console.log(JSON.stringify(reply.result?.result?.value ?? reply.result, null, 2));
ws.close();
