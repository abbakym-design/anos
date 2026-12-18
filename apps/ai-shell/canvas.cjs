'use strict';

const { writeFile } = require('node:fs/promises');

const photos = [
  { id: 'nile', date: '2018-04-01', title: 'Дельта Нила' },
  { id: 'night', date: '2019-09-02', title: 'Нил ночью' },
  { id: 'everest', date: '2023-04-13', title: 'Эверест и Гималаи' },
  { id: 'aurora', date: '2024-09-28', title: 'Полярное сияние над Индийским океаном' },
];

const privateFields = [
  { label: 'Тестовый пароль', options: { maxLength: 64 } },
  { label: 'Тестовый код из СМС', options: { maxLength: 6, pattern: '[0-9]{6}', inputMode: 'numeric' } },
  { label: 'Тестовый номер карты', options: { maxLength: 16, pattern: '[0-9]{16}', inputMode: 'numeric' } },
];

function renderPrivatePreview() {
  // Build the export from fixed labels. It never uses the live form or its pixels.
  const rows = privateFields.map(({ label }, index) => {
    const top = 88 + index * 64;
    return `<text x="24" y="${top}">${label}</text>
  <rect x="24" y="${top + 8}" width="372" height="32" rx="5" fill="#e2e8f0"/>
  <text x="35" y="${top + 29}">Данные скрыты</text>`;
  }).join('\n  ');
  return `<svg xmlns="http://www.w3.org/2000/svg" width="420" height="280" viewBox="0 0 420 280">
  <title>Безопасное превью слепой формы</title>
  <rect width="420" height="280" rx="12" fill="#ffffff"/>
  <g fill="#111827" font-family="sans-serif" font-size="15">
  <text x="24" y="42" font-size="22">Слепой ввод</text>
  ${rows}
  </g>
</svg>\n`;
}

function canvasCommand(text) {
  if (/^(?:провер(?:ь|ка)\s+слепого\s+ввода|тест\s+слепого\s+ввода)$/iu.test(text)) return 'private';
  const action = /^(?:сделай|построй|покажи|создай|открой)\s+(?:(?:фото|тестовый)\s+)?/iu.exec(text);
  if (!action) return;
  const target = text.slice(action[0].length);
  if (/^таймлайн(?:\s|$)/iu.test(target)) return 'timeline';
  if (/^галере(?:ю|я)(?:\s|$)/iu.test(target)) return 'gallery';
}

function createCanvas(changed) {
  let screen;
  let nextId = 0;
  let pending;

  function cancelWait() {
    pending?.();
  }

  function show(kind, title, ids) {
    if (!['timeline', 'gallery', 'private'].includes(kind)) throw new Error('Вид холста не поддерживается.');
    const items = ids === undefined ? photos : Array.isArray(ids) ? photos.filter(photo => ids.includes(photo.id)) : [];
    if (kind !== 'private' && (!items.length || (ids !== undefined && items.length !== ids.length))) {
      throw new Error('Укажите известные идентификаторы снимков без повторов.');
    }
    cancelWait();
    screen = {
      id: ++nextId, kind,
      title: typeof title === 'string' && title.trim() ? title.trim().slice(0, 100) : 'Съёмка Земли с МКС',
      items: kind === 'private' ? [] : [...items].sort((a, b) => b.date.localeCompare(a.date)),
      ...(kind === 'private' ? { fields: privateFields } : {}),
      result: null,
    };
    changed(screen, true);
    return screen.id;
  }

  function submit(id, ids) {
    if (screen?.id !== id || screen.kind === 'private' || !Array.isArray(ids) ||
        ids.length > screen.items.length || new Set(ids).size !== ids.length ||
        ids.some(id => !screen.items.some(item => item.id === id))) {
      return { error: 'Выбор относится к другому холсту.' };
    }
    screen.result = { selectedIds: [...ids] };
    pending?.(screen.result);
    changed(screen, false);
    return screen.result;
  }

  function privateComplete(id) {
    if (screen?.id !== id || screen.kind !== 'private') return { error: 'Форма закрыта.' };
    // This IPC channel never accepts form values.
    screen.result = { complete: true };
    changed(screen, false);
    return screen.result;
  }

  function privateStatus() {
    return { complete: screen?.kind === 'private' && screen.result?.complete === true };
  }

  async function savePrivatePreview(id, selectDestination) {
    if (screen?.id !== id || screen.kind !== 'private') return { error: 'Форма закрыта.' };
    try {
      const filePath = await selectDestination();
      if (!filePath) return { saved: false };
      await writeFile(filePath, renderPrivatePreview(), { mode: 0o600 });
      return { saved: true };
    } catch {
      return { error: 'Не удалось сохранить превью.' };
    }
  }

  function selection(id, signal) {
    signal.throwIfAborted();
    if (screen?.id !== id || screen.kind === 'private') throw new Error('Холст выбора закрыт.');
    if (screen.result) return screen.result;
    if (pending) throw new Error('Выбор уже ожидается.');
    return new Promise(resolve => {
      const finish = (result = { pending: true }) => {
        pending = undefined;
        clearTimeout(timeout);
        signal.removeEventListener('abort', canceled);
        resolve(result);
      };
      const canceled = () => finish();
      const timeout = setTimeout(finish, 30_000);
      pending = finish;
      signal.addEventListener('abort', canceled, { once: true });
    });
  }

  return {
    show, submit, privateComplete, privateStatus, savePrivatePreview, selection, cancelWait,
    get screen() { return screen; },
    get selected() { return screen?.result?.selectedIds; },
  };
}

module.exports = { canvasCommand, createCanvas };
