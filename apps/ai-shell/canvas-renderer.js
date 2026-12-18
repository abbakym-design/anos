'use strict';

const canvasPanel = document.querySelector('#canvas-panel');
const canvasContent = document.querySelector('#canvas-content');
const canvasTitle = document.querySelector('#canvas-title');
const canvasType = document.querySelector('#canvas-type');

function updateCanvasVisibility(visible) {
  canvasPanel.hidden = !visible;
  if (!visible) canvasContent.querySelector('form')?.reset();
}

function element(tag, text, className) {
  const node = document.createElement(tag);
  if (text) node.textContent = text;
  if (className) node.className = className;
  return node;
}

function renderPrivateForm(screen) {
  const exportButton = element('button', 'Сохранить безопасное превью');
  exportButton.type = 'button';
  const exportStatus = element('p', '', 'canvas-status');
  exportStatus.setAttribute('role', 'status');
  exportButton.addEventListener('click', async () => {
    exportButton.disabled = true;
    exportStatus.textContent = '';
    try {
      const result = await window.shell.exportPrivatePreview(screen.id);
      exportStatus.textContent = result?.error || (result?.saved ? 'Превью сохранено.' : '');
    } catch {
      exportStatus.textContent = 'Не удалось сохранить превью.';
    } finally {
      exportButton.disabled = false;
    }
  });
  if (screen.result?.complete) {
    canvasContent.append(element('p', 'Ввод завершён. Агент получает только отметку о завершении.', 'canvas-status'));
    canvasContent.append(exportButton, exportStatus);
    return;
  }
  const form = element('form', '', 'private-form');
  form.autocomplete = 'off';
  form.append(element('p', 'Введите любые тестовые значения. Настоящие пароли и банковские данные здесь не нужны.'));
  for (const { label: caption, options } of screen.fields) {
    const label = element('label', caption);
    const input = element('input');
    Object.assign(input, { type: 'password', required: true, autocomplete: 'off', ...options });
    label.append(input);
    form.append(label);
  }
  const button = element('button', 'Завершить ввод');
  form.append(button);
  form.addEventListener('submit', async event => {
    event.preventDefault();
    form.reset();
    button.disabled = true;
    const result = await window.shell.completePrivateForm(screen.id);
    if (result?.error) canvasContent.append(element('p', result.error, 'canvas-status'));
  });
  canvasContent.append(form, exportButton, exportStatus);
}

function renderPhotos(screen) {
  const selection = new Set(screen.result?.selectedIds || []);
  const actions = element('div', '', 'canvas-confirm');
  const count = element('span', '', 'canvas-status');
  const confirm = element('button', 'Подтвердить выбор');
  function showCount() {
    count.textContent = 'Отмечено ' + selection.size + ' из ' + screen.items.length;
  }
  const confirmed = element('span', screen.result ? 'Выбор подтверждён' : '', 'canvas-status');
  confirm.type = 'button';
  actions.append(count, confirm, confirmed);
  showCount();
  confirm.addEventListener('click', async () => {
    confirm.disabled = true;
    try {
      const result = await window.shell.submitSelection(screen.id, [...selection]);
      if (result?.error) confirmed.textContent = result.error;
    } finally { confirm.disabled = false; }
  });
  canvasContent.append(actions);
  const items = element('div', '', 'canvas-photos ' + (screen.kind === 'timeline' ? 'canvas-timeline' : ''));
  const day = new Intl.DateTimeFormat('ru', { dateStyle: 'medium', timeZone: 'UTC' });
  for (const photo of screen.items) {
    const card = element('label', '', 'canvas-card');
    const picture = element('img');
    picture.src = 'gallery/' + photo.id + '.jpg';
    picture.alt = '';
    picture.loading = 'lazy';
    const caption = element('div', '', 'canvas-caption');
    const checkbox = element('input');
    checkbox.type = 'checkbox';
    checkbox.checked = selection.has(photo.id);
    const label = element('span', photo.title);
    const date = element('time', day.format(new Date(photo.date)));
    date.dateTime = photo.date;
    checkbox.addEventListener('change', () => {
      if (checkbox.checked) selection.add(photo.id);
      else selection.delete(photo.id);
      confirmed.textContent = '';
      showCount();
    });
    caption.append(checkbox, label, date);
    card.append(picture, caption);
    items.append(card);
  }
  canvasContent.append(items, element('p', 'Снимки NASA, МКС', 'canvas-credit'));
}

window.shell.onCanvas(screen => {
  canvasTitle.textContent = screen.title;
  canvasType.textContent = { timeline: 'Таймлайн', gallery: 'Галерея', private: 'Проверка формы' }[screen.kind];
  canvasContent.replaceChildren();
  if (screen.kind === 'private') renderPrivateForm(screen);
  else renderPhotos(screen);
});

document.querySelector('#canvas-close').addEventListener('click', () => window.shell.showCanvas(false));
document.querySelector('#canvas-test-form').addEventListener('click', () => window.shell.showPrivateForm());
