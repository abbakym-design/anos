'use strict';
const el = id => document.getElementById(id);
let ready = false, busy = false;
window.voice.onStatus(data => {
  if (data.modules) { el('modules').textContent = data.modules; ready = data.ready === true; }
  if (data.status) el('status').textContent = data.status;
  if (typeof data.level === 'number') el('level').value = data.level;
  if (data.memory) el('memory').textContent = data.memory;
  if (typeof data.recording === 'boolean') el('status').classList.toggle('recording', data.recording);
  el('record').disabled = !ready || busy;
});
el('record').onclick = async () => {
  busy = true; el('record').disabled = true; el('cancel').disabled = false;
  el('language').disabled = true;
  el('good').disabled = el('bad').disabled = true;
  el('result-state').textContent = el('text').value ? 'Предыдущий текст сохранён. Новая запись обрабатывается…' : 'Запись обрабатывается. Дождитесь результата…';
  try {
    const result = await window.voice.record(el('language').value);
    el('status').textContent = result.status;
    if (typeof result.text === 'string' && result.text.trim()) {
      el('text').value = result.text;
      el('text').scrollTop = 0;
      el('result-state').textContent = `Получен текст · ${result.text.length} символов${result.detectedLanguage ? ' · язык: ' + result.detectedLanguage.toUpperCase() : ''}`;
      const painted = await Promise.race([
        new Promise(resolve => requestAnimationFrame(() => requestAnimationFrame(() => resolve(true)))),
        new Promise(resolve => setTimeout(() => resolve(false), 500)),
      ]);
      const assigned = el('text').value === result.text;
      await window.voice.acknowledge({ id: result.id, assignedCharacters: assigned ? result.text.length : 0, animationFramesObserved: painted });
      el('good').disabled = el('bad').disabled = !assigned;
      if (!assigned) el('result-state').textContent = 'Не удалось поместить текст в поле. Повторите запись.';
    } else {
      el('result-state').textContent = el('text').value ? 'Новая расшифровка не получена. В поле остался предыдущий текст.' : 'Расшифровка не получена. Повторите запись.';
    }
  } catch {
    el('status').textContent = 'Проверка прервана. Можно повторить запись.';
    el('result-state').textContent = 'Новая расшифровка не получена. Можно повторить запись.';
  }
  finally {
    busy = false; el('record').disabled = !ready; el('cancel').disabled = true;
    el('language').disabled = false;
    el('level').value = 0; el('status').classList.remove('recording');
  }
};
function cancel() { window.voice.cancel(); el('status').textContent = 'Отмена. Микрофон выключается…'; }
el('cancel').onclick = cancel;
document.addEventListener('keydown', event => { if (event.key === 'Escape') cancel(); });
for (const [id, correct] of [['good', true], ['bad', false]]) el(id).onclick = async () => {
  await window.voice.rate(correct); el('good').disabled = el('bad').disabled = true;
  el('status').textContent = 'Оценка сохранена. Можно записать следующую фразу.';
};
el('finish').onclick = () => window.voice.finish();
