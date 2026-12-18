'use strict';

const test = require('node:test');
const assert = require('node:assert/strict');
const { createServer } = require('node:http');
const { once } = require('node:events');
const { subscribeToText } = require('../../apps/ai-shell/opencode-stream.cjs');

test('only assistant text reaches the listener before the response closes', async t => {
  const controller = new AbortController();
  const server = createServer((req, res) => {
    res.writeHead(200, { 'Content-Type': 'text/event-stream' });
    res.write('data: {"type":"session.reasoning.delta","data":{"delta":"private"}}\n\n');
    res.write('data: {"type":"session.text.delta","data":{"del');
    setImmediate(() => res.write('ta":"Привет"}}\n\n'));
  });
  t.after(() => {
    controller.abort();
    server.closeAllConnections();
    server.close();
  });
  server.listen(0, '127.0.0.1');
  await once(server, 'listening');
  const url = 'http://127.0.0.1:' + server.address().port;
  const received = [];
  let release;
  const first = new Promise(resolve => { release = resolve; });
  const reader = await subscribeToText({ url }, controller.signal, text => {
    received.push(text);
    release();
  });
  t.after(() => reader.close());
  await first;
  assert.deepEqual(received, ['Привет']);
});
