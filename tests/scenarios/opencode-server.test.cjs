const assert = require('node:assert/strict');
const { test } = require('node:test');
const { mkdtempSync, writeFileSync, rmSync, readFileSync } = require('node:fs');
const { tmpdir } = require('node:os');
const { join } = require('node:path');
const { setTimeout: delay } = require('node:timers/promises');
const { startOpenCodeServer } = require('../../apps/ai-shell/opencode-server.cjs');

function fixture(t, status = 'connected') {
  const cwd = mkdtempSync(join(tmpdir(), 'anos-server-test-'));
  t.after(() => rmSync(cwd, { recursive: true, force: true }));
  const executable = join(cwd, 'server');
  writeFileSync(executable, `#!${process.execPath}
const http = require('node:http');
const fs = require('node:fs');
let calls = 0;
const server = http.createServer((req, res) => {
  const expected = 'Basic ' + Buffer.from('opencode:' + process.env.OPENCODE_PASSWORD).toString('base64');
  if (req.headers.authorization !== expected) { res.writeHead(401).end(); return; }
  calls++;
  fs.writeFileSync('calls', String(calls));
  res.setHeader('content-type', 'application/json');
  res.end(JSON.stringify({data: calls === 1 ? [] : [{name:'anos_browser',status:{status:calls < 3 ? 'pending' : '${status}'}}]}));
});
server.listen(0, '127.0.0.1', () => {
  fs.writeFileSync('pid', String(process.pid));
  console.log(JSON.stringify({url:'http://127.0.0.1:' + server.address().port}));
});
process.stdin.resume();
`, { mode: 0o700 });
  return { executable, cwd, env: { ...process.env }, signal: new AbortController().signal };
}

async function assertStopped(cwd) {
  const pid = Number(readFileSync(join(cwd, 'pid'), 'utf8'));
  for (let i = 0; i < 50; i++) {
    try { process.kill(pid, 0); } catch (error) { if (error.code === 'ESRCH') return; throw error; }
    await delay(20);
  }
  assert.fail('private server survived cleanup');
}

test('waits through empty registry and pending, authenticates, then stops the private server', async t => {
  const options = fixture(t);
  const server = await startOpenCodeServer(options);
  t.after(server.stop);
  assert.equal(readFileSync(join(options.cwd, 'calls'), 'utf8'), '3');
  server.stop();
  await assertStopped(options.cwd);
});

test('rejects a failed MCP connection and cleans up without running a model', async t => {
  const options = fixture(t, 'failed');
  await assert.rejects(startOpenCodeServer(options), /инструменты MCP/);
  await assertStopped(options.cwd);
});

test('abort closes a private server after readiness', async t => {
  const options = fixture(t);
  const controller = new AbortController();
  const server = await startOpenCodeServer({ ...options, signal: controller.signal });
  t.after(server.stop);
  controller.abort();
  await assertStopped(options.cwd);
});
