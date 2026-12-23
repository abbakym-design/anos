'use strict';

const freeModel = 'opencode/deepseek-v4.1-flash-free';
const paidModel = 'opencode/deepseek-v4.1-flash';
const models = [
  { id: freeModel, name: 'DeepSeek V4.1 Flash · бесплатно', paid: false },
  { id: 'opencode/hy4-flash-free', name: 'Hy4 Flash · бесплатно', paid: false },
  { id: paidModel, name: 'DeepSeek V4.1 Flash · платно', paid: true },
  { id: 'opencode/amazon-ergo-1.0', name: 'Amazon Ergo 1.0 · платно', paid: true },
  { id: 'opencode/claude-fable-5-2', name: 'Claude Fable 5.2 · платно', paid: true },
  { id: 'opencode/claude-haiku-5-5', name: 'Claude Haiku 5.5 · платно', paid: true },
  { id: 'opencode/claude-opus-5-5', name: 'Claude Opus 5.5 · платно', paid: true },
  { id: 'opencode/claude-opus-5-6', name: 'Claude Opus 5.6 · платно', paid: true },
  { id: 'opencode/claude-sonnet-5-5', name: 'Claude Sonnet 5.5 · платно', paid: true },
  { id: 'opencode/claude-sonnet-5-6', name: 'Claude Sonnet 5.6 · платно', paid: true },
  { id: 'opencode/deepseek-v4-pro', name: 'DeepSeek V4 Pro · платно', paid: true },
  { id: 'opencode/deepseek-v4.1-flash-fast', name: 'DeepSeek V4.1 Flash 1214 Fast · платно', paid: true },
  { id: 'opencode/deepseek-v4.1-flash-ultra-fast', name: 'DeepSeek V4.1 Flash 1214 Ultra Fast · платно', paid: true },
  { id: 'opencode/gemini-3.5-flash-lite', name: 'Gemini 3.5 Flash Lite · платно', paid: true },
  { id: 'opencode/gemini-3.8-flash', name: 'Gemini 3.8 Flash · платно', paid: true },
  { id: 'opencode/gemini-4-neon', name: 'Gemini 4 Neon · платно', paid: true },
  { id: 'opencode/gemini-helium', name: 'Gemini Helium · платно', paid: true },
  { id: 'opencode/glm-5.3', name: 'GLM-5.3 · платно', paid: true },
  { id: 'opencode/glm-5.3-fast', name: 'GLM-5.3 Fast · платно', paid: true },
  { id: 'opencode/glm-5.3-flash', name: 'GLM-5.3-Flash · платно', paid: true },
  { id: 'opencode/gpt-5.1-codex-mini', name: 'GPT-5.1 Codex Mini · платно', paid: true },
  { id: 'opencode/gpt-5.3-codex', name: 'GPT-5.3 Codex · платно', paid: true },
  { id: 'opencode/gpt-5.3-codex-spark', name: 'GPT-5.3 Codex Spark · платно', paid: true },
  { id: 'opencode/gpt-5.4-mini', name: 'GPT-5.4 Mini · платно', paid: true },
  { id: 'opencode/gpt-5.4-nano', name: 'GPT-5.4 Nano · платно', paid: true },
  { id: 'opencode/gpt-5.5', name: 'GPT-5.5 · платно', paid: true },
  { id: 'opencode/gpt-5.5-pro', name: 'GPT-5.5 Pro · платно', paid: true },
  { id: 'opencode/gpt-5.6-terra', name: 'GPT-5.6 Terra · платно', paid: true },
  { id: 'opencode/gpt-6-luna', name: 'GPT-6 Luna · платно', paid: true },
  { id: 'opencode/gpt-6.2-astra', name: 'GPT-6.2 Astra · платно', paid: true },
  { id: 'opencode/gpt-6.2-sol', name: 'GPT-6.2 Sol · платно', paid: true },
  { id: 'opencode/gpt-6.3-astra', name: 'GPT-6.3 Astra · платно', paid: true },
  { id: 'opencode/grok-4.7', name: 'Grok 4.7 · платно', paid: true },
  { id: 'opencode/grok-build-0.1', name: 'Grok Build 0.1 · платно', paid: true },
  { id: 'opencode/hy4', name: 'Hy4 · платно', paid: true },
  { id: 'opencode/kimi-k3', name: 'Kimi K3 · платно', paid: true },
  { id: 'opencode/kimi-k3.1-pro', name: 'Kimi K3.1 Pro · платно', paid: true },
  { id: 'opencode/kimi-k3.1-pro-fast', name: 'Kimi K3.1 Pro Fast · платно', paid: true },
  { id: 'opencode/minimax-m3', name: 'MiniMax-M3 · платно', paid: true },
  { id: 'opencode/minimax-m3.1-flash', name: 'MiniMax M3.1 Flash · платно', paid: true },
  { id: 'opencode/mistral-large-4', name: 'Mistral Large 4 · платно', paid: true },
  { id: 'opencode/muse-ember-1.0', name: 'Muse Ember 1.0 · платно', paid: true },
  { id: 'opencode/muse-ember-1.1', name: 'Muse Ember 1.1 · платно', paid: true },
  { id: 'opencode/muse-spark-1.3', name: 'Muse Spark 1.3 · платно', paid: true },
  { id: 'opencode/muse-wonder-1.0', name: 'Muse Wonder · платно', paid: true },
  { id: 'opencode/nemotron-3.5-super-vl', name: 'Nemotron 3.5 Super VL · платно', paid: true },
  { id: 'opencode/qwen3.6-plus', name: 'Qwen3.6 Plus · платно', paid: true },
  { id: 'opencode/qwen3.8-flash', name: 'Qwen3.8 Flash · платно', paid: true },
  { id: 'opencode/qwen3.8-max', name: 'Qwen3.8 Max · платно', paid: true },
  { id: 'opencode/qwen3.8-omni-flash', name: 'Qwen3.8 Omni Flash · платно', paid: true },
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
