'use strict';

const { spawn } = require('node:child_process');
const { randomUUID, createHash } = require('node:crypto');
const { existsSync, copyFileSync, mkdtempSync, readFileSync, writeFileSync, rmSync, statfsSync, mkdirSync, lstatSync, linkSync, unlinkSync } = require('node:fs');
const { join } = require('node:path');
const { once } = require('node:events');
const { readVaultState, writeVaultState } = require('./vault-state.cjs');

const kernels = new Set(['photos', 'video', 'pdf']);

function markPDF(record) {
  if (record.kind === 'pdf' || record.extension === '.pdf') {
    return { ...record, untrustedDocument: true };
  }
  return record;
}

function workbenchCommand(text) {
  if (/^удали\s+все\s+(?:фото|фотографии)\s+в\s+облаке[.!]?$/iu.test(text)) return 'trash-photos';
  if (/^(?:открой|покажи)\s+демо[- ]облако[.!]?$/iu.test(text)) return 'demo';
  if (/^(?:открой|покажи)\s+(?:верстак|облако)[.!]?$/iu.test(text)) return 'open';
}

function createWorkbench(root, runtime, changed, vault) {
  const script = join(root, 'services/workbench/runner.py');
  let profile;
  let demo;
  let entries = [];
  let listingMayBePartial = false;
  let checked = [];
  let uploaded = [];
  let trash = [];
  let externalTrash;
  let profileId;
  let result;
  let busy;
  let expiry;
  let status = 'Выберите папку WebDAV или откройте демо-облако.';

  function snapshot() {
    return {
      status, busy: Boolean(busy), entries, checked, uploaded,
      cloud: profile && (profile.fixture ? 'Демо WebDAV' : new URL(profile.url).host),
      demo: profile?.fixture === true,
      trash: profile?.fixture ? trash : (externalTrash?.files || []).map(({ id, name, etag }) =>
        ({ id, name, canRestore: Boolean(etag) })),
      trashPage: !profile?.fixture && externalTrash && { previous: externalTrash.previous, next: externalTrash.next },
      canTrash: Boolean(trashBinding()),
      result: result && { ...result.details, name: result.name },
    };
  }

  function send() { changed(snapshot()); }

  function clearResult() {
    clearTimeout(expiry);
    if (result) rmSync(result.dir, { recursive: true, force: true });
    result = undefined;
  }

  function cancel() {
    busy?.abort();
  }

  function discard() {
    if (busy) return;
    clearResult();
    status = 'Временный результат удалён.';
    send();
  }

  function requireRam() {
    if (process.platform !== 'linux' || statfsSync(runtime).type !== 0x01021994) {
      throw new Error('В текущей системе недоступен Верстак в оперативной памяти.');
    }
    const swaps = readFileSync('/proc/swaps', 'utf8').trim().split('\n').slice(1);
    if (swaps.some(row => !/^\/dev\/zram[0-9]+\s/u.test(row))) {
      throw new Error('На этой системе включена дисковая подкачка. Верстак требует хранения файлов в памяти.');
    }
  }

  async function run(operation, options, dir = runtime) {
    const signal = AbortSignal.any([busy.signal, AbortSignal.timeout(105_000)]);
    signal.throwIfAborted();
    const child = spawn(process.env.ANOS_PYTHON || 'python3', [script], {
      cwd: dir, env: { PATH: '/usr/bin:/bin', LANG: 'C.UTF-8', PYTHONDONTWRITEBYTECODE: '1' },
      detached: true, stdio: ['pipe', 'pipe', 'ignore'],
    });
    const abort = () => {
      if (!child.pid) return;
      try { process.kill(-child.pid, 'SIGKILL'); } catch (error) {
        if (error.code !== 'ESRCH') child.kill();
      }
    };
    signal.addEventListener('abort', abort, { once: true });
    child.stdin.on('error', () => {});
    child.stdin.end(JSON.stringify({ operation, ...(operation === 'preview-pdf' ? {} : { profile }), ...options }));
    let output = '';
    child.stdout.setEncoding('utf8');
    child.stdout.on('data', chunk => {
      output += chunk;
      if (output.length > 200000) abort();
    });
    try {
      const [code] = await once(child, 'close');
      signal.throwIfAborted();
      if (code !== 0 || output.length > 200000) throw new Error('Процесс Верстака завершился ошибкой.');
      const reply = JSON.parse(output);
      if (reply.error) throw new Error(reply.error);
      return reply;
    } finally { signal.removeEventListener('abort', abort); }
  }

  async function perform(message, action) {
    if (busy) return { error: 'Дождитесь окончания операции Верстака.' };
    busy = new AbortController();
    status = message;
    send();
    try {
      requireRam();
      return await action();
    } catch (error) {
      status = busy.signal.aborted ? 'Операция отменена.' :
        error.name === 'TimeoutError' ? 'Операция не уложилась в лимит времени.' : error.message;
      return { error: status };
    } finally {
      busy = undefined;
      send();
    }
  }

  function setEntries(list) {
    listingMayBePartial = list.length >= 300;
    entries = list.filter(entry => !uploaded.some(file => file.name === entry.name))
      .map(entry => markPDF({ ...entry, id: randomUUID() }));
    checked = [];
  }

  function connect(url, user, password) {
    const valid = value => typeof value === 'string' && !/[\x00-\x1f\x7f]/u.test(value);
    if (!valid(url) || !valid(user) || !valid(password) || url.length > 1500 ||
        user.length > 256 || password.length > 512 || user.includes(':')) {
      return { error: 'Проверьте адрес WebDAV и реквизиты.' };
    }
    let address;
    try { address = new URL(url); } catch { return { error: 'Введите HTTPS-адрес папки WebDAV.' }; }
    if (address.protocol !== 'https:' || address.username || address.password || address.search || address.hash) {
      return { error: 'Введите HTTPS-адрес папки без пароля и параметров в ссылке.' };
    }
    return perform('Подключаю папку WebDAV…', async () => {
      const previous = profile;
      profile = { url: address.href, user, password };
      try {
        const { entries: list } = await run('list', {});
        writeVaultState(vault, 'webdav.json', profile);
        clearResult();
        uploaded = [];
        externalTrash = undefined;
        profileId = randomUUID();
        setEntries(list);
        status = 'Папка WebDAV открыта.';
      } catch (error) {
        profile = previous;
        throw error;
      }
    });
  }

  function restoreCloud() {
    if (profile || busy) return;
    const saved = readVaultState(vault, 'webdav.json', null);
    if (saved) return connect(saved.url, saved.user, saved.password);
  }

  function startDemo() {
    const storage = mkdtempSync(join(runtime, 'demo-dav-'));
    const files = join(root, 'services/workbench/demo');
    const gallery = join(root, 'apps/ai-shell/gallery');
    for (const name of ['aurora.jpg', 'everest.jpg', 'night.jpg', 'nile.jpg']) copyFileSync(join(gallery, name), join(storage, name));
    copyFileSync(join(gallery, 'aurora.jpg'), join(storage, 'aurora-copy.jpg'));
    for (const name of ['clip-a.mp4', 'clip-b.mp4', 'document-a.pdf', 'document-b.pdf']) {
      copyFileSync(join(files, name), join(storage, name));
    }
    const bundled = join(root, 'workbench-tools/rclone');
    const child = spawn(existsSync(bundled) ? bundled : '/usr/bin/rclone',
      ['serve', 'webdav', '--config', '/dev/null', '--addr', '127.0.0.1:0', '--dir-cache-time', '0s', storage], {
        env: { PATH: '/usr/bin:/bin', LANG: 'C.UTF-8', HOME: storage }, stdio: ['ignore', 'ignore', 'pipe'],
      });
    const ready = new Promise((resolve, reject) => {
      let line = '';
      const error = () => finish(new Error('Демо-сервер WebDAV не запустился.'));
      const timer = setTimeout(error, 4500);
      function finish(error, url) {
        clearTimeout(timer);
        child.stderr.off('data', data);
        child.off('error', failed);
        child.off('exit', errorExit);
        if (error) {
          child.kill();
          reject(error);
        } else resolve(url);
      }
      const failed = () => error();
      const errorExit = () => error();
      function data(chunk) {
        line = (line + chunk).slice(-4096);
        const match = /WebDav Server started on (http:\/\/127\.0\.0\.1:[0-9]+\/)/u.exec(line);
        if (match) finish(null, match[1]);
      }
      child.stderr.on('data', data);
      child.once('error', failed);
      child.once('exit', errorExit);
    });
    child.on('error', () => {});
    child.on('close', () => {
      rmSync(storage, { recursive: true, force: true });
      if (demo?.child === child) demo = undefined;
    });
    child.stderr.resume();
    demo = { child, ready, storage };
    trash = [];
  }

  function openDemo() {
    return perform('Открываю демо-облако…', async () => {
      const previous = profile;
      if (!demo) startDemo();
      const url = await demo.ready;
      profile = { url, fixture: true };
      try {
        const { entries: list } = await run('list', {});
        if (previous?.url !== url) {
          clearResult();
          profileId = randomUUID();
          uploaded = list.filter(file => /^ANOS-(?:photos|video|pdf)-[0-9a-f]{12}\.(?:zip|mp4|pdf)$/u.test(file.name))
            .map(({ name, bytes }) => ({ name, bytes }));
        }
        setEntries(list);
        status = 'Демо-облако открыто. Выберите фотографии, клипы или PDF.';
      } catch (error) {
        profile = previous;
        throw error;
      }
    });
  }

  function select(ids) {
    if (busy || !Array.isArray(ids) || ids.length > 8 || ids.some(id => !entries.some(entry => entry.id === id && entry.kind))) {
      return { error: 'Выберите до восьми поддерживаемых файлов.' };
    }
    checked = [...new Set(ids)];
    if (result) clearResult();
    status = 'Выбрано файлов · ' + checked.length;
    send();
  }

  function prepare(kind) {
    const selection = checked.map(id => entries.find(entry => entry.id === id));
    if (!profile || !kernels.has(kind) || !selection.length || selection.some(entry => entry.kind !== kind)) {
      return { error: 'Выберите файлы одного поддерживаемого типа.' };
    }
    return perform('Верстак готовит результат…', async () => {
      clearResult();
      const dir = mkdtempSync(join(runtime, 'workbench-'));
      try {
        const details = markPDF(await run('prepare', { kind, names: selection.map(entry => entry.name) }, dir));
        if (!['.zip', '.mp4', '.pdf'].includes(details.extension)) throw new Error('Верстак не вернул результат.');
        const name = 'ANOS-' + kind + '-' + randomUUID().slice(0, 12) + details.extension;
        result = { dir, details, name };
        expiry = setTimeout(discard, 30 * 60 * 1000).unref();
        status = 'Результат готов к выгрузке.';
        return { result: details };
      } finally {
        if (!result) rmSync(dir, { recursive: true, force: true });
      }
    });
  }

  function publish(name) {
    if (!profile || !result || name !== result.name) return { error: 'Сначала подготовьте результат на Верстаке.' };
    return perform('Выгружаю и сверяю контрольную сумму…', async () => {
      const published = await run('publish', { name, sha256: result.details.sha256 }, result.dir);
      uploaded.push({ name: published.uploaded, bytes: result.details.size });
      clearResult();
      status = 'Загружен и проверен файл ' + published.uploaded;
      return published;
    });
  }

  function publishBinding(name) {
    if (busy || !profile || name !== result?.name || !result) return null;
    return { profileId, name, size: result.details.size, sha256: result.details.sha256,
      destination: profile.fixture ? 'Демо WebDAV' : new URL(profile.url).host };
  }

  function stageExternal(source, getFile) {
    return perform(source === 'scan' ? 'Сканирую в Верстак…' : 'Копирую файл с USB в Верстак…', async () => {
      const { bytes, extension, label } = await getFile(busy.signal);
      busy.signal.throwIfAborted();
      const magic = extension === '.pdf' ? bytes.subarray(0, 5).toString() === '%PDF-' :
        extension === '.mp4' ? bytes.subarray(4, 8).toString() === 'ftyp' :
          ['.jpg', '.jpeg'].includes(extension) && bytes[0] === 255 && bytes[1] === 216;
      let text;
      if (extension === '.txt' && bytes.length && bytes.length <= 16 * 1024 * 1024 && !bytes.includes(0)) {
        try { text = new TextDecoder('utf-8', { fatal: true }).decode(bytes); } catch { text = undefined; }
      }
      if ((!magic && text === undefined) || !bytes.length || bytes.length > 16 * 1024 * 1024) {
        throw new Error('Файл недоступен или имеет неподдерживаемый формат.');
      }
      clearResult();
      const dir = mkdtempSync(join(runtime, 'workbench-'));
      try {
        writeFileSync(join(dir, 'result' + extension), bytes, { mode: 0o600, flag: 'wx' });
        const sha256 = createHash('sha256').update(bytes).digest('hex');
        const details = { size: bytes.length, sha256, extension, files: 1, sourceLabel: label };
        if (text !== undefined) {
          details.untrustedText = true;
          details.text = text.slice(0, 64 * 1024);
          details.textTruncated = text.length > 64 * 1024;
        }
        result = { dir, name: 'ANOS-' + source + '-' + randomUUID().slice(0, 12) + extension,
          details: markPDF(details) };
        expiry = setTimeout(discard, 30 * 60 * 1000).unref();
        status = 'Файл готов на Верстаке.';
      } finally { if (!result) rmSync(dir, { recursive: true, force: true }); }
    });
  }

  function printBinding() {
    if (busy || result?.details.extension !== '.pdf') return null;
    return { name: result.name, label: result.details.sourceLabel || result.name,
      size: result.details.size, sha256: result.details.sha256 };
  }

  function printBytes(sha256) {
    if (printBinding()?.sha256 !== sha256) throw new Error('Документ на Верстаке изменился.');
    const file = readFileSync(join(result.dir, 'result.pdf'));
    if (createHash('sha256').update(file).digest('hex') !== sha256) throw new Error('Документ изменился.');
    return file;
  }

  function printPreview() {
    const file = printBinding();
    if (!file) return { error: 'Подготовьте PDF на Верстаке.' };
    return perform('Готовлю предпросмотр первой страницы…', async () => {
      const dir = result.dir;
      const image = join(dir, 'preview.png');
      try {
        await run('preview-pdf', { sha256: file.sha256 }, dir);
        const bytes = readFileSync(image);
        if (bytes.length > 2 * 1024 * 1024) throw new Error('Предпросмотр превышает допустимый размер.');
        status = 'Первая страница готова к просмотру.';
        return { bytes };
      } finally { rmSync(image, { force: true }); }
    });
  }

  function trashBinding() {
    if (busy || !profile || !checked.length) return null;
    const files = entries.filter(entry => checked.includes(entry.id));
    if (profile.fixture) {
      return demo ? { profileId, names: files.map(file => file.name) } : null;
    }
    if (!files.length || files.some(file => !file.etag)) return null;
    const address = new URL(profile.url);
    return { profileId, destination: address.host + address.pathname.replace(/\/$/u, '') + '/.anos-trash/',
      files: files.map(({ name, etag, bytes }) => ({ name, etag, bytes })) };
  }

  function selectPhotosForTrash() {
    if (!profile) return { error: 'Подключите папку WebDAV.' };
    if (busy) return { error: 'Дождитесь окончания операции Верстака.' };
    const photos = entries.filter(file => file.kind === 'photos');
    if (!photos.length) return { error: 'В открытой папке нет фотографий JPEG.' };
    if (listingMayBePartial || photos.length > 8) {
      return { error: 'Выберите на Верстаке до восьми фотографий за одно подтверждение.' };
    }
    return select(photos.map(file => file.id));
  }

  function moveFile(source, target) {
    if (!lstatSync(source).isFile()) throw new Error('В корзину можно перенести только обычный файл.');
    // A hard link reserves the new name atomically. The original is removed
    // only after the new directory entry exists in the same fixture storage.
    linkSync(source, target);
    unlinkSync(source);
  }

  function moveToTrash(binding) {
    if (binding.profileId !== profileId) return { error: 'Подтверждённая папка уже закрыта.' };
    if (!profile?.fixture) {
      return perform('Перемещаю в корзину WebDAV…', async () => {
        const { moved, failure } = await run('trash', { files: binding.files });
        if (moved.length) {
          clearResult();
          entries = entries.filter(file => !moved.includes(file.name));
          checked = [];
        }
        externalTrash = undefined;
        status = 'Перемещено в корзину WebDAV · ' + moved.length + (failure ? '. ' + failure : '');
        return failure ? { error: status } : { moved: moved.length };
      });
    }
    const { names } = binding;
    if (!demo) return { error: 'Демо-облако закрыто.' };
    return perform('Перемещаю в корзину демо-облака…', async () => {
      const directory = join(demo.storage, '.trash');
      mkdirSync(directory, { mode: 0o700, recursive: true });
      for (const name of names) {
        const id = randomUUID();
        moveFile(join(demo.storage, name), join(directory, id));
        trash.push({ id, name, expires: Date.now() + 30 * 24 * 60 * 60 * 1000 });
      }
      clearResult();
      setEntries((await run('list', {})).entries);
      status = 'Перемещено в демо-корзину · ' + names.length;
    });
  }

  function restore(id) {
    if (profile && !profile.fixture) {
      const file = externalTrash?.files.find(row => row.id === id);
      if (!file?.etag) return { error: 'Версия файла неизвестна. Обновите корзину WebDAV.' };
      return perform('Восстанавливаю файл из корзины WebDAV…', async () => {
        await run('trash-restore', { id: file.id, name: file.name, etag: file.etag });
        externalTrash.files = externalTrash.files.filter(row => row.id !== id);
        status = 'Файл восстановлен · ' + file.name;
        try {
          setEntries((await run('list', {})).entries);
        } catch {
          status += '. Обновите список файлов.';
        }
      });
    }
    const row = trash.find(file => file.id === id);
    if (!profile?.fixture || !demo || !row) return { error: 'Файл в демо-корзине недоступен.' };
    return perform('Восстанавливаю файл из корзины…', async () => {
      if (existsSync(join(demo.storage, row.name))) throw new Error('Файл с таким именем уже есть.');
      moveFile(join(demo.storage, '.trash', row.id), join(demo.storage, row.name));
      trash = trash.filter(file => file.id !== id);
      setEntries((await run('list', {})).entries);
      status = 'Файл восстановлен · ' + row.name;
    });
  }

  function listTrash(offset) {
    if (!profile || profile.fixture || !Number.isSafeInteger(offset) || offset < 0) {
      return { error: 'Корзина WebDAV недоступна.' };
    }
    return perform('Загружаю корзину WebDAV…', async () => {
      externalTrash = await run('trash-list', { offset });
      status = externalTrash.files.length ? 'Корзина WebDAV открыта.' : 'На этой странице корзины нет файлов.';
    });
  }

  function refreshFiles() {
    if (!profile) return { error: 'Подключите папку WebDAV.' };
    return perform('Обновляю список файлов…', async () => {
      setEntries((await run('list', {})).entries);
      status = 'Список файлов обновлён.';
    });
  }

  return {
    snapshot, send, connect, restoreCloud, openDemo, select, prepare, publish, discard, cancel,
    publishBinding, trashBinding, selectPhotosForTrash, moveToTrash, restore, listTrash, refreshFiles,
    stageExternal, printBinding, printBytes, printPreview,
    selected: () => entries.filter(entry => checked.includes(entry.id)).map(({ id, name, kind }) => markPDF({ id, name, kind })),
    dispose() {
      cancel();
      clearResult();
      demo?.child.kill();
    },
  };
}

module.exports = { createWorkbench, workbenchCommand };
