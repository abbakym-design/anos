'use strict';

const { spawn } = require('node:child_process');
const { randomBytes } = require('node:crypto');
const { createInterface } = require('node:readline');
const { setTimeout: delay } = require('node:timers/promises');

// A fresh OpenCode location may expose an empty MCP registry until discovery finishes.
// Keep a private server for this task and wait before making a billable request.
async function startOpenCodeServer({ executable, cwd, env, signal, mcpNames = ['anos_browser'] }) {
  signal.throwIfAborted();
  const password = randomBytes(32).toString('base64url');
  const serverEnv = { ...env, OPENCODE_PASSWORD: password };
  const child = spawn(executable, ['serve', '--stdio', '--hostname', '127.0.0.1', '--port', '0'], {
    cwd, env: serverEnv, detached: true, stdio: ['pipe', 'pipe', 'ignore'],
  });
  const stop = () => {
    child.stdin.destroy();
    if (child.pid) {
      try { process.kill(-child.pid, 'SIGKILL'); }
      catch (error) { if (error.code !== 'ESRCH') throw error; }
    }
    signal.removeEventListener('abort', stop);
  };
  signal.addEventListener('abort', stop, { once: true });
  const startup = AbortSignal.any([signal, AbortSignal.timeout(45_000)]);
  const lines = createInterface({ input: child.stdout });
  try {
    const url = await new Promise((resolve, reject) => {
      const fail = () => { cleanup(); reject(new Error('OpenCode: сервер не запустился.')); };
      const cleanup = () => {
        startup.removeEventListener('abort', fail);
        child.removeListener('error', fail);
        child.removeListener('exit', fail);
        lines.removeListener('line', ready);
      };
      const ready = line => {
        try {
          const value = JSON.parse(line);
          if (!/^http:\/\/127\.0\.0\.1:\d+$/.test(value.url)) return;
          cleanup();
          resolve(value.url);
        } catch { /* Only the readiness JSON is used. Never log server output. */ }
      };
      startup.addEventListener('abort', fail, { once: true });
      child.once('error', fail);
      child.once('exit', fail);
      lines.on('line', ready);
      if (startup.aborted) fail();
    });
    const headers = { Authorization: 'Basic ' + Buffer.from('opencode:' + password).toString('base64') };
    while (true) {
      startup.throwIfAborted();
      const response = await fetch(url + '/api/mcp?directory=' + encodeURIComponent(cwd), { headers, signal: startup });
      if (!response.ok) throw new Error('OpenCode: недоступна проверка MCP.');
      const result = await response.json();
      const required = mcpNames.map(name => result.data?.find(server => server.name === name));
      if (required.every(server => server?.status?.status === 'connected')) return { url, headers, env: serverEnv, stop };
      if (required.some(server => server && !['connected', 'pending'].includes(server.status?.status))) {
        throw new Error('OpenCode: не удалось подключить инструменты MCP.');
      }
      await delay(250, undefined, { signal: startup });
    }
  } catch (error) {
    stop();
    throw error;
  } finally {
    lines.close();
    child.stdout.resume();
  }
}

module.exports = { startOpenCodeServer };
