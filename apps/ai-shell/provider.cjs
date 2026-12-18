'use strict';

const freeModel = 'opencode/deepseek-v4.1-flash-free';
const paidModel = 'opencode/deepseek-v4.1-flash';
const models = [
  { id: freeModel, name: 'DeepSeek V4.1 Flash · бесплатно', paid: false },
  { id: 'opencode/hy4-flash-free', name: 'Hy4 Flash · бесплатно', paid: false },
  { id: paidModel, name: 'DeepSeek V4.1 Flash · платно', paid: true },
];
const consoleModels = 'https://opencode.ai/console/api/v1/models';

function modelFor(apiKey) {
  return apiKey ? paidModel : freeModel;
}

function selectModel(id, hasKey) {
  const model = models.find(model => model.id === id);
  return model && (!model.paid || hasKey) ? model : undefined;
}

function modelCommand(prompt) {
  const match = /^(?:\/model|модель)(?:\s+(\S+))?$/iu.exec(prompt);
  if (!match) return undefined;
  const id = match[1];
  if (!id) return '';
  return models.find(model => model.id === id || model.id.endsWith('/' + id))?.id ?? id;
}

function fallbackFor(primary, reserve) {
  return reserve && reserve !== primary ? selectModel(reserve, false)?.id : undefined;
}

async function checkConsoleKey(session, apiKey, proxy, selected = paidModel) {
  if (!apiKey) return { message: 'Сначала добавьте ключ OpenCode Console.' };

  const route = proxy ? 'Через прокси' : 'Напрямую';
  const result = message => ({ message: route + ' · ' + message });
  try {
    await session.setProxy(proxy
      ? { mode: 'fixed_servers', proxyRules: proxy } : { mode: 'direct' });
    await session.closeAllConnections();
    const response = await session.fetch(consoleModels, {
      headers: { Authorization: 'Bearer ' + apiKey, Accept: 'application/json' },
      credentials: 'omit',
      cache: 'no-store',
      redirect: 'manual',
      signal: AbortSignal.timeout(8000),
    });
    if (response.status === 401) return result('OpenCode отклонил ключ (HTTP 401).');
    if (response.status === 403) return result('Нет доступа к каталогу моделей (HTTP 403). Проверьте право Models Read.');
    if (!response.ok) return result('OpenCode вернул HTTP ' + response.status + '.');

    const catalog = await response.json();
    if (!catalog || typeof catalog !== 'object' || Array.isArray(catalog)) {
      return result('OpenCode вернул каталог в неизвестном формате.');
    }
    const [provider, model] = selected.split('/');
    return result(Object.hasOwn(catalog[provider]?.models || {}, model)
      ? 'Ключ принят, выбранная модель есть в каталоге. Ответ и баланс проверяются при отправке сообщения.'
      : 'Ключ принят, выбранной модели нет в каталоге аккаунта.');
  } catch {
    return result('Не удалось проверить ключ. Проверьте подключение к OpenCode.');
  }
}

module.exports = { modelFor, models, selectModel, modelCommand, fallbackFor, checkConsoleKey };
