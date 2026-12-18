'use strict';

const { spawn, execFileSync } = require('node:child_process');
const { existsSync, mkdirSync, rmSync } = require('node:fs');
const { join } = require('node:path');
const http = require('node:http');

const voiceRoot = '/opt/anos/voice';
const whisper = join(voiceRoot, 'bin/whisper-server');
const arecord = join(voiceRoot, 'bin/arecord');
const model = join(voiceRoot, 'share/ggml-base.bin');
const bwrap = existsSync('/opt/anos/workbench-tools/bwrap')
  ? '/opt/anos/workbench-tools/bwrap' : '/usr/bin/bwrap';

function audioWav(pcm) {
  const header = Buffer.alloc(44);
  header.write('RIFF');
  header.writeUInt32LE(pcm.length + 36, 4);
  header.write('WAVEfmt ', 8);
  header.writeUInt32LE(16, 16);
  header.writeUInt16LE(1, 20);
  header.writeUInt16LE(1, 22);
  header.writeUInt32LE(16000, 24);
  header.writeUInt32LE(32000, 28);
  header.writeUInt16LE(2, 32);
  header.writeUInt16LE(16, 34);
  header.write('data', 36);
  header.writeUInt32LE(pcm.length, 40);
  return Buffer.concat([header, pcm]);
}

function postAudio(socket, audio, language, signal) {
  return new Promise((resolve, reject) => {
    const boundary = 'ANOSVoiceBoundary';
    const fields = {
      language,
      translate: 'false',
      detect_language: 'false',
      response_format: 'verbose_json',
      no_language_probabilities: 'true',
      temperature: '0',
      temperature_inc: '0',
      best_of: '5',
      beam_size: '5',
      max_context: '0',
    };
    const parts = Object.entries(fields).map(([key, value]) => Buffer.from(
      `--${boundary}\r\nContent-Disposition: form-data; name="${key}"\r\n\r\n${value}\r\n`));
    parts.push(Buffer.from(`--${boundary}\r\nContent-Disposition: form-data; name="file"; filename="speech.wav"\r\nContent-Type: audio/wav\r\n\r\n`),
      audio, Buffer.from(`\r\n--${boundary}--\r\n`));
    const body = Buffer.concat(parts);
    const request = http.request({
      socketPath: socket,
      path: '/inference',
      method: 'POST',
      signal: AbortSignal.any([signal, AbortSignal.timeout(90000)]),
      headers: { 'Content-Type': `multipart/form-data; boundary=${boundary}`, 'Content-Length': body.length },
    }, response => {
      const chunks = [];
      let size = 0;
      response.on('data', chunk => {
        size += chunk.length;
        if (size > 200000) request.destroy(new Error('Oversized response'));
        else chunks.push(chunk);
      });
      response.once('end', () => {
        try {
          if (response.statusCode !== 200) throw new Error('STT failed');
          const result = JSON.parse(Buffer.concat(chunks).toString('utf8'));
          if (result.task !== 'transcribe') throw new Error('Unexpected STT task');
          const name = String(result.language || '').toLowerCase();
          resolve({
            text: typeof result.text === 'string' ? result.text.trim().slice(0, 3000) : '',
            language: { english: 'en', russian: 'ru' }[name] || (/^[a-z]{2,3}$/u.test(name) ? name : undefined),
          });
        } catch { reject(new Error('Не удалось получить расшифровку. Повторите запись.')); }
      });
      response.once('error', reject);
    });
    request.once('error', reject);
    request.setTimeout(90000, () => request.destroy(new Error('STT timed out')));
    request.end(body);
  });
}

class VoiceInput {
  constructor(runtime, changed) {
    this.runtime = runtime;
    this.voiceRuntime = join(runtime, 'voice');
    mkdirSync(this.voiceRuntime, { mode: 0o700 });
    this.socket = join(this.voiceRuntime, 'whisper.sock');
    this.changed = changed;
    this.server = undefined;
    this.active = undefined;
    this.recorder = undefined;
    this.ready = undefined;
  }

  status(message, recording = false, level = 0) {
    this.changed({ busy: Boolean(this.active), recording, level, message });
  }

  get isBusy() {
    return Boolean(this.active);
  }

  async startServer(signal) {
    if (this.server?.exitCode === null && existsSync(this.socket)) return;
    if (this.ready) return this.ready;
    if (![whisper, arecord, model, bwrap].every(existsSync)) {
      throw new Error('Голосовой модуль пока не установлен на Acer.');
    }
    rmSync(this.socket, { force: true });
    // Bubblewrap rejects the ambient capabilities inherited from the kiosk session.
    const child = spawn('/usr/bin/setpriv', ['--ambient-caps=-all', '--inh-caps=-all', '--', bwrap,
      '--unshare-all', '--die-with-parent', '--new-session', '--cap-drop', 'ALL',
      '--clearenv', '--setenv', 'LANG', 'C.UTF-8', '--setenv', 'HOME', '/tmp',
      '--setenv', 'TMPDIR', '/tmp', '--dev', '/dev', '--tmpfs', '/tmp',
      '--bind', this.voiceRuntime, '/work', '--ro-bind', voiceRoot, '/voice',
      '--ro-bind', '/usr/lib/x86_64-linux-gnu', '/usr/lib/x86_64-linux-gnu',
      '--dir', '/lib64', '--ro-bind', '/lib64/ld-linux-x86-64.so.2', '/lib64/ld-linux-x86-64.so.2',
      '--symlink', 'usr/lib', '/lib', '--chdir', '/work',
      '/voice/bin/whisper-server',
      '--host', '/work/whisper.sock',
      '--model', '/voice/share/ggml-base.bin',
      '--threads', '4',
      '--language', 'auto',
      '--no-gpu',
      '--max-context', '0',
      '--no-fallback',
      '--best-of', '5',
      '--beam-size', '5',
    ], {
      cwd: this.voiceRuntime,
      env: { PATH: '/usr/bin:/bin', LANG: 'C.UTF-8', HOME: this.voiceRuntime, TMPDIR: this.voiceRuntime },
      stdio: 'ignore',
      detached: true,
    });
    this.server = child;
    this.ready = new Promise((resolve, reject) => {
      let done = false;
      const finish = error => {
        if (done) return;
        done = true;
        clearInterval(check);
        clearTimeout(timeout);
        signal.removeEventListener('abort', abort);
        child.removeListener('exit', exited);
        child.removeListener('error', failed);
        this.ready = undefined;
        if (error) {
          this.server = undefined;
          rmSync(this.socket, { force: true });
          if (child.exitCode === null && child.signalCode === null) this.stopServer('SIGTERM');
        }
        error ? reject(error) : resolve();
      };
      const abort = () => finish(new Error('Запись отменена.'));
      const exited = () => finish(new Error('Не удалось запустить локальное распознавание.'));
      const failed = () => finish(new Error('Не удалось запустить локальное распознавание.'));
      const check = setInterval(() => {
        if (existsSync(this.socket)) finish();
        else if (child.exitCode !== null) finish(new Error('Не удалось запустить локальное распознавание.'));
      }, 100);
      const timeout = setTimeout(() => finish(new Error('Локальное распознавание не запустилось вовремя.')), 45000);
      signal.addEventListener('abort', abort, { once: true });
      child.once('exit', exited);
      child.once('error', failed);
      if (signal.aborted) abort();
    });
    return this.ready;
  }

  async capture(signal) {
    const mixer = args => execFileSync(join(voiceRoot, 'bin/amixer'), ['-c', 'PCH', ...args], {
      encoding: 'utf8', timeout: 3000, stdio: ['ignore', 'pipe', 'ignore'],
    });
    const controls = ['Capture Source', 'Capture Volume', 'Capture Switch'];
    const original = controls.map(name => {
      const values = mixer(['cget', 'name=' + name]).match(/^\s*: values=((?:on|off|\d+)(?:,(?:on|off|\d+))*)\s*$/mu)?.[1];
      if (!values) throw new Error('Не удалось подготовить микрофон.');
      return { name, values };
    });
    let child;
    try {
      mixer(['sset', 'Internal Mic', 'cap']);
      mixer(['sset', 'Capture', '75%', 'cap']);
      signal.throwIfAborted();
      child = spawn(arecord, ['-q', '-D', 'plughw:CARD=PCH,DEV=0', '-t', 'raw', '-f', 'S16_LE', '-r', '16000', '-c', '1', '-d', '6'], {
        env: { PATH: '/usr/bin:/bin', LANG: 'C.UTF-8', HOME: this.runtime },
        stdio: ['ignore', 'pipe', 'ignore'],
      });
      this.recorder = child;
      return await new Promise((resolve, reject) => {
        let timer;
        let bytes = 0;
        let done = false;
        const chunks = [];
        const finish = (error, value) => {
          if (done) return;
          done = true;
          clearTimeout(timer);
          signal.removeEventListener('abort', abort);
          error ? reject(error) : resolve(value);
        };
        const abort = () => {
          child.kill('SIGKILL');
          finish(new Error('Запись отменена.'));
        };
        child.stdout.on('data', chunk => {
          bytes += chunk.length;
          if (bytes > 32000 * 7) {
            child.kill('SIGKILL');
            finish(new Error('Запись превысила лимит длительности.'));
            return;
          }
          chunks.push(chunk);
          let peak = 0;
          for (let index = 0; index + 1 < chunk.length; index += 2) {
            peak = Math.max(peak, Math.abs(chunk.readInt16LE(index) / 32768));
          }
          this.status('Идёт запись · говорите', true, Math.min(100, peak * 180));
        });
        child.once('error', () => finish(new Error('Не удалось начать запись. Проверьте микрофон.')));
        child.once('close', code => {
          if (signal.aborted) return finish(new Error('Запись отменена.'));
          if (code !== 0 || bytes < 32000) return finish(new Error('Звук не записан. Проверьте микрофон.'));
          finish(undefined, audioWav(Buffer.concat(chunks)));
        });
        timer = setTimeout(() => {
          child.kill('SIGKILL');
          finish(new Error('Запись остановлена по времени.'));
        }, 9000);
        signal.addEventListener('abort', abort, { once: true });
        if (signal.aborted) abort();
      });
    } finally {
      this.recorder = undefined;
      if (child && child.exitCode === null && child.signalCode === null) child.kill('SIGKILL');
      let restored = true;
      for (const { name, values } of original) {
        try { mixer(['cset', 'name=' + name, values]); } catch { restored = false; }
      }
      if (!restored) this.changed({ busy: false, message: 'Проверьте переключатель микрофона.' });
    }
  }

  async record(language) {
    if (this.active) return { error: 'Дождитесь окончания распознавания.' };
    if (!['ru', 'en', 'auto'].includes(language)) return { error: 'Выберите язык распознавания.' };
    const controller = new AbortController();
    this.active = controller;
    try {
      this.status('Готовлю локальное распознавание. Первый запуск может занять время.');
      await this.startServer(controller.signal);
      controller.signal.throwIfAborted();
      this.status('Запись начнётся сейчас. Говорите отчётливо.');
      const audio = await this.capture(controller.signal);
      controller.signal.throwIfAborted();
      this.status('Распознаю речь локально на Acer.');
      const result = await postAudio(this.socket, audio, language, controller.signal);
      if (!result.text) throw new Error('Речь не распознана. Можно повторить запись.');
      return { text: result.text, language: result.language, status: 'Проверьте текст и исправьте его перед отправкой.' };
    } catch (error) {
      return { error: error.message || 'Не удалось распознать речь. Можно повторить запись.' };
    } finally {
      this.active = undefined;
      this.status('Микрофон выключен.');
    }
  }

  cancel() {
    if (this.active) this.active.abort();
    this.recorder?.kill('SIGKILL');
    return { status: 'Запись отменена.' };
  }

  dispose() {
    this.cancel();
    if (this.server && this.server.exitCode === null) this.stopServer('SIGTERM');
    rmSync(this.socket, { force: true });
  }

  stopServer(signal) {
    if (!this.server || this.server.exitCode !== null) return;
    try { process.kill(-this.server.pid, signal); }
    catch (error) { if (error.code !== 'ESRCH') this.server.kill(signal); }
  }
}

module.exports = { VoiceInput };
