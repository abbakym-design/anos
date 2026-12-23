'use strict';

const wb = id => document.getElementById('wb-' + id);
const workbenchPanel = document.getElementById('workbench-panel');
const wbStatus = wb('status');
let workbenchState = { entries: [], checked: [] };
const labels = { photos: 'Фото', video: 'Клип', pdf: 'PDF' };
const untrustedPDF = 'Недоверенный PDF';
const preparations = {
  photos: 'Обработать фото и пропустить копии',
  video: 'Собрать видеомонтаж',
  pdf: 'Объединить PDF',
};

function updateWorkbenchVisibility(visible) {
  workbenchPanel.hidden = !visible;
  if (!visible) wb('password').value = '';
}

function workbenchSize(bytes) {
  return typeof bytes === 'number' ? (bytes / 1024).toLocaleString('ru', { maximumFractionDigits: 1 }) + ' КиБ' : 'Размер неизвестен';
}

async function wbAction(run) {
  try {
    const response = await run();
    if (response?.error) wbStatus.textContent = response.error;
  } catch {
    wbStatus.textContent = 'Не удалось связаться с Верстаком.';
  }
}

function renderWorkbenchFiles() {
  const view = wb('files');
  const search = wb('search').value.toLocaleLowerCase('ru').trim();
  const checked = new Set(workbenchState.checked);
  const rows = workbenchState.entries.filter(file => file.name.toLocaleLowerCase('ru').includes(search));
  view.replaceChildren(...rows.map(file => {
    const row = document.createElement('label');
    row.className = 'wb-file';
    const checkbox = document.createElement('input');
    checkbox.type = 'checkbox';
    checkbox.checked = checked.has(file.id);
    checkbox.disabled = workbenchState.busy || !file.kind || (!checkbox.checked && checked.size >= 8);
    checkbox.addEventListener('change', () => {
      const current = new Set(workbenchState.checked);
      if (checkbox.checked) current.add(file.id);
      else current.delete(file.id);
      wbAction(() => window.shell.selectCloudFiles([...current]));
    });
    const name = document.createElement('span');
    name.textContent = file.name;
    const type = document.createElement('small');
    type.textContent = [file.untrustedDocument ? untrustedPDF : labels[file.kind] || 'Другой формат',
      workbenchSize(file.bytes)].join(' · ');
    row.append(checkbox, name, type);
    return row;
  }));
  wb('count').textContent = 'Файлов ' + rows.length + ' · Выбрано ' + checked.size;
}

function selectedTask() {
  const kinds = new Set(workbenchState.entries.filter(file => workbenchState.checked.includes(file.id)).map(file => file.kind));
  return kinds.size === 1 ? [...kinds][0] : undefined;
}

window.shell.onWorkbench(state => {
  workbenchState = state;
  wb('cloud').textContent = state.cloud || '';
  wbStatus.textContent = state.status;
  wb('inventory').hidden = !state.cloud;
  wb('demo').disabled = !!state.busy;
  wb('connect').querySelector('button').disabled = !!state.busy;
  wb('cancel').hidden = !state.busy;
  wb('trash').hidden = wb('refresh').hidden = !state.cloud;
  wb('trash').textContent = state.demo ? 'В демо-корзину' : 'В корзину';
  wb('trash').disabled = !state.canTrash;
  wb('refresh').disabled = wb('show-trash').disabled = !!state.busy;
  wb('show-trash').hidden = !state.cloud || state.demo;
  wb('trash-list').hidden = !state.trash.length && !state.trashPage;
  wb('trash-title').textContent = state.demo ? 'Демо-корзина' : 'Корзина WebDAV';
  wb('trash-previous').hidden = state.trashPage?.previous == null;
  wb('trash-next').hidden = state.trashPage?.next == null;
  wb('trash-previous').disabled = wb('trash-next').disabled = !!state.busy;
  wb('trash-files').replaceChildren(...state.trash.map(file => {
    const row = document.createElement('li');
    const restore = document.createElement('button');
    restore.type = 'button';
    restore.textContent = 'Восстановить';
    restore.disabled = !!state.busy || file.canRestore === false;
    restore.addEventListener('click', () => wbAction(() => window.shell.restoreTrashFile(file.id)));
    row.append(file.name, restore);
    return row;
  }));
  renderWorkbenchFiles();
  const kind = selectedTask();
  wb('prepare').disabled = !kind || !!state.busy;
  wb('prepare').textContent = preparations[kind] || 'Подготовить выбранное';
  wb('output').hidden = !state.result;
  wb('pdf-note').hidden = !state.result?.untrustedDocument;
  wb('text-note').hidden = state.result?.untrustedText !== true;
  wb('text').hidden = typeof state.result?.text !== 'string';
  wb('text').textContent = typeof state.result?.text === 'string' ? state.result.text : '';
  wb('publish').disabled = !!state.busy;
  wb('discard').disabled = !!state.busy;
  wb('uploaded').hidden = !state.uploaded.length;
  wb('uploaded-files').replaceChildren(...state.uploaded.map(file => {
    const line = document.createElement('li');
    line.textContent = file.name + ' · ' + workbenchSize(file.bytes);
    return line;
  }));
  if (!state.result) return;
  const { name, size, photos, duplicates, pages, clips, audio, sourceLabel } = state.result;
  const facts = [sourceLabel || name, workbenchSize(size)];
  if (Number.isInteger(photos)) facts.push('Фото ' + photos, 'Точных копий ' + duplicates.length);
  if (Number.isInteger(clips)) facts.push('Клипов ' + clips, audio ? 'со звуком' : 'без звука');
  if (Number.isInteger(pages)) facts.push('Страниц ' + pages);
  if (state.result.textTruncated) facts.push('Показаны первые 64 КиБ');
  wb('details').textContent = facts.join(' · ');
  wb('duplicates').replaceChildren(...(duplicates || []).map(copy => {
    const line = document.createElement('li');
    line.textContent = copy.name + ' совпадает с ' + copy.duplicateOf;
    return line;
  }));
});

wb('close').addEventListener('click', () => window.shell.showWorkbench(false));
wb('search').addEventListener('input', renderWorkbenchFiles);
wb('demo').addEventListener('click', () => wbAction(window.shell.openDemoCloud));
wb('cancel').addEventListener('click', () => wbAction(window.shell.cancelWorkbench));
wb('prepare').addEventListener('click', () => wbAction(() => window.shell.prepareSelection(selectedTask())));
wb('trash').addEventListener('click', () => wbAction(window.shell.trashSelection));
wb('refresh').addEventListener('click', () => wbAction(window.shell.refreshCloudFiles));
wb('show-trash').addEventListener('click', () => wbAction(() => window.shell.listTrash(0)));
wb('trash-previous').addEventListener('click', () => wbAction(() => window.shell.listTrash(workbenchState.trashPage.previous)));
wb('trash-next').addEventListener('click', () => wbAction(() => window.shell.listTrash(workbenchState.trashPage.next)));
wb('publish').addEventListener('click', () => wbAction(() => window.shell.publishWorkbench(workbenchState.result?.name)));
wb('discard').addEventListener('click', () => wbAction(window.shell.discardWorkbench));
wb('connect').addEventListener('submit', event => {
  event.preventDefault();
  const password = wb('password').value;
  wb('password').value = '';
  wbAction(() => window.shell.connectWebDAV(wb('url').value, wb('user').value, password));
});
