'use strict';

let uiLanguage = 'en';
let uiStrings = {};
let uiEntries = [];
let uiLocales = [];
let uiLocaleLoaded = false;

function translateUiText(value) {
  const text = String(value);
  if (!/[А-Яа-яЁё]/.test(text)) return text;
  let out = text;
  for (const [source, translated] of uiEntries) {
    if (out.includes(source)) out = out.split(source).join(translated);
  }
  return out;
}

// Dynamic messages are assigned through textContent throughout the renderer
// (and the auxiliary renderers). Translate them centrally once locales arrive.
if (typeof Node !== 'undefined' && Node.prototype) {
  const nativeText = Object.getOwnPropertyDescriptor(Node.prototype, 'textContent');
  Object.defineProperty(Node.prototype, 'textContent', {
    configurable: true, enumerable: nativeText.enumerable,
    get() { return nativeText.get.call(this); },
    set(value) {
      let next = typeof value === 'string' ? value : value;
      if (typeof next === 'string') {
        const element = this.nodeType === 1 ? this : this.parentElement;
        if (!(element && element.closest && element.closest('#transcript'))) next = translateUiText(next);
      }
      nativeText.set.call(this, next);
    },
  });
}

function translateDom(root = document) {
  if (!uiLocaleLoaded || typeof document.createTreeWalker !== 'function') return;
  const walker = document.createTreeWalker(root, NodeFilter.SHOW_TEXT);
  const nodes = [];
  while (walker.nextNode()) {
    const node = walker.currentNode;
    if (!node.parentNode || ['SCRIPT', 'STYLE', 'NOSCRIPT'].includes(node.parentNode.tagName)) continue;
    const text = node.nodeValue || '';
    const translated = translateUiText(text);
    if (translated !== text) { const value = text.trim(); if (value) node.nodeValue = text.replace(value, translated.trim()); }
  }
  for (const element of root.querySelectorAll ? root.querySelectorAll('[placeholder],[aria-label],[title]') : []) {
    for (const name of ['placeholder', 'aria-label', 'title']) {
      if (!element.hasAttribute(name)) continue;
      const value = element.getAttribute(name);
      const translated = translateUiText(value);
      if (translated !== value) element.setAttribute(name, translated);
    }
  }
  document.documentElement.lang = uiLanguage;
}

async function loadUiLocale() {
  if (!window.shell || typeof window.shell.i18n !== 'function') return;
  try {
    const result = await window.shell.i18n();
    if (!result || result.error) return;
    uiLanguage = result.language || 'en';
    uiLocales = Array.isArray(result.languages) ? result.languages : [];
    uiStrings = result.strings && typeof result.strings === 'object' ? result.strings : {};
    uiEntries = Object.entries(uiStrings).sort((a, b) => b[0].length - a[0].length);
    uiLocaleLoaded = true;
    const select = byId('ui-language');
    if (select) {
      select.replaceChildren(...uiLocales.map(locale => new Option(locale.name, locale.code)));
      select.value = uiLanguage;
    }
    translateDom(document);
  } catch {}
}

const form = document.querySelector('form');
const prompt = document.querySelector('#prompt');
const stop = document.querySelector('#stop');
const status = document.querySelector('#status');
const requestProgress = document.querySelector('#request-progress');
const requestProgressTrack = document.querySelector('#request-progress-track');
const requestProgressFill = document.querySelector('#request-progress-fill');
const requestProgressText = document.querySelector('#request-progress-text');
const voiceRecord = document.querySelector('#voice-record');
const voiceCancel = document.querySelector('#voice-cancel');
const voiceLanguage = document.querySelector('#voice-language');
const voiceStatus = document.querySelector('#voice-status');
const voiceLevel = document.querySelector('#voice-level');
const send = form.querySelector('[type=submit]');
const transcript = document.querySelector('#transcript');

let chatLog = [];
function persistChat() {
  window.shell.saveChat(chatLog).catch(() => {});
}
function rememberMessage(role, text) {
  chatLog.push({ role, text });
  if (chatLog.length > 200) chatLog.shift();
  persistChat();
}

let nextRequestID = 0;
let currentReply;
let voiceBusy = false;

const timingStorageKey = 'anos.requestTimings.v1';
const defaultEstimateMs = 25000;
let progressTimer;

function readRequestTimings() {
  try {
    const value = JSON.parse(localStorage.getItem(timingStorageKey) || '{}');
    return value && typeof value === 'object' && !Array.isArray(value) ? value : {};
  } catch {
    return {};
  }
}

function saveRequestTimings(value) {
  try { localStorage.setItem(timingStorageKey, JSON.stringify(value)); } catch {}
}

function estimateRequestMs(model) {
  const timings = readRequestTimings();
  const own = timings[model];
  if (own && Number.isFinite(own.avg) && own.avg > 0) return own.avg;
  const averages = Object.values(timings).map(entry => entry && entry.avg)
    .filter(value => Number.isFinite(value) && value > 0);
  if (averages.length) return averages.reduce((sum, value) => sum + value, 0) / averages.length;
  return defaultEstimateMs;
}

function rememberRequestTime(model, elapsedMs) {
  if (!model || !Number.isFinite(elapsedMs) || elapsedMs <= 0) return;
  const timings = readRequestTimings();
  const previous = timings[model];
  const previousAvg = previous && Number.isFinite(previous.avg) && previous.avg > 0 ? previous.avg : 0;
  const avg = previousAvg ? previousAvg * 0.5 + elapsedMs * 0.5 : elapsedMs;
  timings[model] = { avg: Math.round(avg), samples: Math.min((previous?.samples || 0) + 1, 50) };
  saveRequestTimings(timings);
}

function renderRequestProgress(percent, width) {
  const left = Math.max(0, Math.min(100, Math.round(percent)));
  requestProgressFill.style.width = Math.max(0, Math.min(100, width)).toFixed(1) + '%';
  requestProgressTrack.setAttribute('aria-valuenow', String(left));
  requestProgressText.textContent = 'Осталось ~' + left + '%';
}

function stopRequestProgress(completed) {
  if (progressTimer) { clearInterval(progressTimer); progressTimer = undefined; }
  if (!completed) {
    requestProgress.hidden = true;
    return;
  }
  requestProgressFill.style.width = '100%';
  requestProgressTrack.setAttribute('aria-valuenow', '100');
  requestProgressText.textContent = 'Готово';
  setTimeout(() => {
    if (!sending) requestProgress.hidden = true;
  }, 600);
}

function startRequestProgress(model) {
  stopRequestProgress(false);
  const estimate = estimateRequestMs(model);
  const started = performance.now();
  requestProgress.hidden = false;
  renderRequestProgress(100, 0);
  const tick = () => {
    const fraction = (performance.now() - started) / estimate;
    if (fraction <= 1) {
      renderRequestProgress(Math.max(0, 100 - fraction * 100), Math.min(99.5, fraction * 100));
    } else {
      renderRequestProgress(0, 99.5);
    }
  };
  tick();
  progressTimer = setInterval(tick, 200);
}

function updateVoiceControls() {
  voiceRecord.disabled = voiceBusy || sending || form.hidden;
  voiceCancel.disabled = !voiceBusy;
  voiceLanguage.disabled = voiceBusy || sending || form.hidden;
  send.disabled = !ready || !activeModel || sending || voiceBusy || !setup.hidden;
}

window.shell.onVoiceStatus(data => {
  if (typeof data.busy === 'boolean') {
    voiceBusy = data.busy;
    updateVoiceControls();
  }
  if (data.message) voiceStatus.textContent = data.message;
  if (typeof data.level === 'number') voiceLevel.value = data.level;
  voiceStatus.classList.toggle('recording', data.recording === true);
});

voiceRecord.addEventListener('click', async () => {
  voiceBusy = true;
  updateVoiceControls();
  voiceStatus.textContent = 'Подготавливаю микрофон и локальное распознавание…';
  try {
    const result = await window.shell.recordVoice(voiceLanguage.value);
    if (result?.error) {
      voiceStatus.textContent = result.error;
      return;
    }
    if (!result?.text) {
      voiceStatus.textContent = 'Речь не распознана. Можно повторить запись.';
      return;
    }
    const currentText = prompt.value.trim();
    const separator = currentText ? '\n' : '';
    const remaining = Math.max(0, prompt.maxLength - currentText.length - separator.length);
    const recognized = result.text.slice(0, remaining);
    prompt.value = currentText + separator + recognized;
    prompt.focus();
    prompt.setSelectionRange(prompt.value.length, prompt.value.length);
    voiceStatus.textContent = (result.language ? result.language.toUpperCase() + ' · ' : '') +
      (recognized.length < result.text.length ? 'Текст обрезан по лимиту. ' : '') +
      'Проверьте текст и исправьте его перед отправкой.';
  } catch {
    voiceStatus.textContent = 'Не удалось распознать речь. Можно повторить запись.';
  } finally {
    voiceBusy = false;
    voiceLevel.value = 0;
    updateVoiceControls();
  }
});

voiceCancel.addEventListener('click', () => window.shell.cancelVoice());

function append(role, text, remember = true) {
  document.querySelector('#chat-hint').hidden = true;
  const message = document.createElement('article');
  message.className = 'message ' + role;
  const label = document.createElement('strong');
  label.textContent = role === 'user' ? 'Вы' : 'AI Shell';
  const paragraph = document.createElement('p');
  paragraph.textContent = text;
  message.append(label, paragraph);
  transcript.append(message);
  if (transcript.children.length > 101) transcript.children[1].remove();
  message.scrollIntoView({ block: 'nearest' });
  if (remember) rememberMessage(role, text);
  return paragraph;
}

window.shell.loadChat().then(rows => {
  if (!Array.isArray(rows)) return;
  chatLog = rows.filter(row => row && ['user', 'assistant'].includes(row.role) &&
    typeof row.text === 'string').slice(-200);
  for (const row of chatLog) append(row.role, row.text, false);
}).catch(() => {});

window.shell.onText(({ requestID, text }) => {
  if (requestID !== currentReply?.id || !text) return;
  status.textContent = 'Отвечает · ' + currentReply.model;
  currentReply.body ??= append('assistant', '', false);
  const atBottom = transcript.scrollHeight - transcript.scrollTop - transcript.clientHeight < 40;
  currentReply.body.textContent = text;
  if (atBottom) transcript.scrollTop = transcript.scrollHeight;
});

window.shell.onModel(({ requestID, model, reason }) => {
  if (requestID !== currentReply?.id) return;
  currentReply.model = model;
  status.textContent = reason + ' Резервная модель · ' + model;
});

prompt.addEventListener('keydown', event => {
  if (event.key !== 'Enter' || event.shiftKey || event.isComposing) return;
  event.preventDefault();
  if (!send.disabled) form.requestSubmit();
});

form.addEventListener('submit', async event => {
  event.preventDefault();
  const text = prompt.value.trim();
  if (!text || send.disabled) return;
  append('user', text);
  prompt.value = '';
  sending = true;
  updateSend();
  stop.disabled = false;
  const reply = { id: ++nextRequestID, model: activeModel };
  currentReply = reply;
  status.textContent = activeModel ? 'Ожидание ответа · ' + activeModel : 'Ожидание OpenCode…';
  const requestStarted = performance.now();
  startRequestProgress(reply.model);
  let requestCompleted = false;
  try {
    const result = await window.shell.submit(text, reply.id);
    if (result.usage) rememberRequestTime(result.model || reply.model, performance.now() - requestStarted);
    requestCompleted = true;
    if (result.text) {
      reply.body ??= append('assistant', '', false);
      reply.body.textContent = result.text;
      rememberMessage('assistant', result.text);
    } else if (reply.body && reply.body.textContent) {
      rememberMessage('assistant', reply.body.textContent);
    }
    if (result.provider) displayProvider(result.provider);
    if (result.usage) displayUsage(result.usage);
    status.textContent = [result.status, result.model,
      result.usage?.limitReached ? 'Достигнут порог расхода' : ''].filter(Boolean).join(' · ');
  } catch {
    status.textContent = 'Не удалось запустить задачу';
  } finally {
    currentReply = undefined;
    sending = false;
    updateSend();
    stop.disabled = true;
    prompt.focus();
    stopRequestProgress(requestCompleted);
  }
});

stop.addEventListener('click', () => window.shell.stop());

const byId = id => document.getElementById(id);
const setup = byId('setup');
const settings = byId('settings');
const toolbar = byId('web-toolbar');
const tabsBar = byId('web-tabs');
const webNav = byId('web-nav');
const backButton = byId('web-back');
const forwardButton = byId('web-forward');
const reloadButton = byId('web-reload');
const fullscreenButton = byId('web-fullscreen');
const chatWidth = byId('chat-width');
const youtubeControl = byId('youtube-control');
const canvasToggle = byId('canvas-toggle');
const workbenchToggle = byId('workbench-toggle');
const setupMessage = byId('setup-message');
const provider = byId('provider');
const modelChoice = byId('model-choice');
const reserveChoice = byId('reserve-model');
const usageLimit = byId('usage-limit');
const usageButton = byId('usage');
const usageInfo = byId('usage-info');
let usageVisible = false;
let availableModels = [];
let savedReserve = '';
let ready = false;
let sending = false;
let tabState = { tabs: [] };
let activeModel = '';
let providerHasKey = false;
let checkingProvider = false;
let allowAutoEntry = true;
let wifiEditing = false;
let automaticEntry = false;
let chatFramePending = false;
let chatReported = false;
let uiReadyReported = false;
let uiReadyPending = false;

function updateSend() {
  send.disabled = !ready || !activeModel || sending || voiceBusy || !setup.hidden;
  updateVoiceControls();
  if (send.disabled || chatReported || chatFramePending) return;
  chatFramePending = true;
  requestAnimationFrame(() => requestAnimationFrame(() => {
    chatFramePending = false;
    if (send.disabled || form.hidden || prompt.disabled || !prompt.getClientRects().length) return;
    chatReported = true;
    window.shell.reportStartup({ kind: 'chat-ready', automatic: automaticEntry }).catch(() => {});
  }));
}

function reportUiReady() {
  if (uiReadyReported || uiReadyPending) return;
  uiReadyPending = true;
  requestAnimationFrame(() => requestAnimationFrame(() => {
    uiReadyPending = false;
    if (!setup.hidden) return;
    uiReadyReported = true;
    window.shell.reportStartup({ kind: 'ui-ready', automatic: automaticEntry }).catch(() => {});
  }));
}

function enterWhenReady() {
  if (ready && activeModel && allowAutoEntry && !wifiEditing && !setup.hidden) {
    automaticEntry = true;
    allowAutoEntry = false;
    displaySetup(false);
  } else {
    updateSend();
  }
}

function displaySetup(visible) {
  setup.hidden = !visible;
  form.hidden = visible;
  transcript.hidden = visible;
  status.hidden = visible;
  if (visible) stopRequestProgress(false);
  usageInfo.hidden = visible || !usageVisible;
  settings.setAttribute('aria-expanded', String(visible));
  updateLayout();
  window.shell.showSetup(visible).catch(() => {});
  updateSend();
  if (!visible) reportUiReady();
  if (!visible) prompt.focus();
}

function updateLayout() {
  const canvasVisible = setup.hidden && tabState.showCanvas === true;
  const workbenchVisible = setup.hidden && tabState.showWorkbench === true;
  const split = setup.hidden && (tabState.active !== undefined || canvasVisible || workbenchVisible);
  document.body.classList.toggle('with-split', split);
  toolbar.hidden = !setup.hidden || (!tabState.tabs.length && !canvasVisible && !workbenchVisible);
  chatWidth.disabled = !split;
  canvasToggle.setAttribute('aria-expanded', String(canvasVisible));
  workbenchToggle.setAttribute('aria-expanded', String(workbenchVisible));
  updateCanvasVisibility(canvasVisible);
  updateWorkbenchVisibility(workbenchVisible);
  const fullscreen = setup.hidden && tabState.webFullscreen === true &&
    tabState.tabs.length > 0 && !canvasVisible && !workbenchVisible;
  document.body.classList.toggle('web-fullscreen', fullscreen);
  fullscreenButton.textContent = translateUiText(fullscreen ? 'Свернуть' : 'На весь экран');
  fullscreenButton.title = translateUiText(fullscreen ? 'Свернуть окно сайта (Esc)' : 'Развернуть сайт на весь экран');
  fullscreenButton.setAttribute('aria-label', translateUiText(fullscreen ? 'Свернуть окно сайта' : 'Развернуть сайт на весь экран'));
  fullscreenButton.setAttribute('aria-pressed', String(fullscreen));
  const controllable = typeof tabState.youtubeControl === 'boolean' && !canvasVisible && !workbenchVisible;
  youtubeControl.hidden = !controllable;
  youtubeControl.textContent = tabState.youtubeControl ? 'Передать управление мне' : 'Разрешить управление YouTube';
  youtubeControl.setAttribute('aria-pressed', String(controllable && !tabState.youtubeControl));
}

function applyNavigation(nav) {
  const tabControllable = tabState.active !== undefined && !tabState.showCanvas && !tabState.showWorkbench;
  webNav.hidden = !tabControllable;
  backButton.disabled = !tabControllable || nav?.canGoBack !== true;
  forwardButton.disabled = !tabControllable || nav?.canGoForward !== true;
  reloadButton.disabled = !tabControllable || nav?.canReload === false;
}

function refreshNavigation() {
  if (typeof window.shell.tabNavState !== 'function') return;
  window.shell.tabNavState().then(applyNavigation).catch(() => {});
}

window.shell.onTabs(state => {
  tabState = state;
  if (typeof state.canGoBack === 'boolean') applyNavigation(state);
  else refreshNavigation();
  tabsBar.replaceChildren(...state.tabs.map(({ id, label }) => {
    const tab = document.createElement('span');
    const activate = document.createElement('button');
    activate.type = 'button';
    activate.textContent = label;
    activate.setAttribute('aria-pressed', String(id === state.active));
    activate.addEventListener('click', () => window.shell.selectTab(id));
    const close = document.createElement('button');
    close.type = 'button';
    close.textContent = '×';
    close.setAttribute('aria-label', 'Закрыть ' + label);
    close.addEventListener('click', () => window.shell.closeTab(id));
    tab.append(activate, close);
    return tab;
  }));
  updateLayout();
});
backButton.addEventListener('click', () => window.shell.goBackTab());
fullscreenButton.addEventListener('click', () => {
  const next = !(tabState.webFullscreen === true);
  tabState.webFullscreen = next;
  updateLayout();
  const top = next ? Math.ceil(toolbar.getBoundingClientRect().bottom) : 0;
  window.shell.setWebFullscreen(next, top).catch(() => {});
});
window.addEventListener('resize', () => {
  if (document.body.classList.contains('web-fullscreen')) {
    window.shell.setWebFullscreen(true, Math.ceil(toolbar.getBoundingClientRect().bottom)).catch(() => {});
  }
});
forwardButton.addEventListener('click', () => window.shell.goForwardTab());
reloadButton.addEventListener('click', () => window.shell.reloadTab());
chatWidth.addEventListener('input', () => {
  document.documentElement.style.setProperty('--chat-width', chatWidth.value + 'vw');
  window.shell.resizeChat(Number(chatWidth.value));
});
youtubeControl.addEventListener('click', () => window.shell.enableYouTube(!tabState.youtubeControl));
canvasToggle.addEventListener('click', () => window.shell.showCanvas(!tabState.showCanvas));
workbenchToggle.addEventListener('click', () => {
  if (!setup.hidden) {
    keepSettings();
    displaySetup(false);
    return window.shell.showWorkbench(true);
  }
  return window.shell.showWorkbench(!tabState.showWorkbench);
});

async function refreshNetwork() {
  const button = byId('refresh');
  if (button.disabled) return;
  button.disabled = true;
  let timeout;
  try {
    const result = await Promise.race([
      window.shell.checkNetwork(),
      new Promise(resolve => {
        timeout = setTimeout(() => resolve({ error: 'Служба проверки не ответила.' }), 10_000);
      }),
    ]);
    if (result.error) throw new Error(result.error);
    displayNetwork(result);
  } catch {
    ready = false;
    byId('connection-status').textContent = 'Не удалось определить состояние сети.';
  } finally {
    clearTimeout(timeout);
    button.disabled = false;
    updateSend();
  }
}

function displayNetwork(result) {
  byId('ethernet').textContent = 'Кабель · ' + result.ethernet;
  const ssh = byId('lab-ssh');
  ssh.hidden = result.sshAddress === undefined;
  ssh.textContent = result.sshAddress ? 'SSH · root@' + result.sshAddress : 'SSH · подключите Wi-Fi или Ethernet';
  byId('wifi').textContent = 'Wi-Fi · ' + result.wifi;
  byId('vpn').textContent = result.hiddifyAvailable ? result.vpn : 'Клиент в образе отсутствует';
  byId('connection-status').textContent = result.message;
  ready = result.ready === true;
  enterWhenReady();
}

function setupAction(id, action) {
  const button = byId(id);
  button.addEventListener('click', async () => {
    button.disabled = true;
    setupMessage.textContent = '';
    try {
      const result = await action();
      if (result?.error) setupMessage.textContent = result.error;
    } catch {
      setupMessage.textContent = 'Не удалось выполнить действие.';
    } finally {
      button.disabled = false;
    }
  });
}

setupAction('scan', async () => {
  wifiEditing = true;
  byId('wifi-input').hidden = true;
  const networks = await window.shell.scanWifi();
  if (networks.error || !networks.length) wifiEditing = false;
  if (networks.error) return networks;
  byId('ssid').replaceChildren(...networks.map(network =>
    new Option(network.name + (network.security && network.security !== '--' ? ' · ' + network.security : ''), network.bssid)));
  byId('wifi-input').hidden = !networks.length;
  if (!networks.length) setupMessage.textContent = 'Доступные сети не найдены.';
});
setupAction('join', async () => {
  const input = byId('wifi-password');
  const password = input.value;
  input.value = '';
  const result = await window.shell.connectWifi(byId('ssid').value, password);
  if (!result?.error) {
    wifiEditing = false;
    ready = false;
  }
  await refreshNetwork();
  return result;
});
async function reportVpn(result) {
  if (result?.canceled) return result;
  if (!result?.error) {
    setupMessage.textContent = 'Hiddify запускается. Выполняется проверка OpenCode.';
    await refreshNetwork();
  }
  return result;
}
setupAction('connect-vpn', async () => {
  const input = byId('subscription');
  const subscription = input.value;
  input.value = '';
  return reportVpn(await window.shell.connectVpn(subscription));
});
const usbImportDialog = byId('usb-import-dialog');
const usbImportTitle = byId('usb-import-title');
const usbImportStatus = byId('usb-import-status');
const usbImportList = byId('usb-import-list');
let usbImportResolve = null;

function closeUsbImport(value) {
  const resolve = usbImportResolve;
  usbImportResolve = null;
  if (usbImportDialog.open) usbImportDialog.close();
  if (resolve) resolve(value);
}

function chooseUsbFile(title) {
  return new Promise(async resolve => {
    let volumes;
    try { volumes = await window.shell.usbVolumes(); } catch { volumes = []; }
    const items = [];
    for (const volume of volumes || []) {
      for (const file of volume.files || []) items.push({ volume: volume.id, name: file.name, label: volume.label || 'USB' });
    }
    if (!items.length) {
      setupMessage.textContent = 'На USB-флешке нет доступных файлов. Вставьте флешку и попробуйте снова.';
      resolve(null);
      return;
    }
    usbImportTitle.textContent = title;
    usbImportStatus.textContent = 'Файлы на флешке:';
    usbImportList.replaceChildren(...items.map(item => {
      const button = document.createElement('button');
      button.type = 'button';
      button.textContent = item.label + ' · ' + item.name;
      button.addEventListener('click', () => closeUsbImport({ volume: item.volume, name: item.name }));
      return button;
    }));
    usbImportResolve = resolve;
    usbImportDialog.showModal();
  });
}
byId('usb-import-cancel').addEventListener('click', () => closeUsbImport(null));
usbImportDialog.addEventListener('close', () => closeUsbImport(null));
usbImportDialog.addEventListener('cancel', event => { event.preventDefault(); closeUsbImport(null); });

setupAction('import-vpn', async () => {
  const chosen = await chooseUsbFile('Выберите файл подписки Hiddify');
  if (!chosen) return chosen;
  return reportVpn(await window.shell.importVpnUsb(chosen.volume, chosen.name));
});
setupAction('disconnect-vpn', async () => {
  await window.shell.disconnectVpn();
  await refreshNetwork();
});
function displayProviderInput() {
  byId('key-input').hidden = provider.value !== 'key';
  const choices = availableModels.filter(model => model.paid === (provider.value === 'key'));
  modelChoice.replaceChildren(...choices.map(model => new Option(model.name, model.id)));
  if (choices.some(model => model.id === activeModel)) modelChoice.value = activeModel;
  displayReserve(savedReserve);
}
function displayReserve(selected) {
  const choices = availableModels.filter(model => !model.paid && model.id !== modelChoice.value);
  reserveChoice.replaceChildren(new Option('Не выбрана', ''),
    ...choices.map(model => new Option(model.name, model.id)));
  reserveChoice.value = choices.some(model => model.id === selected) ? selected : '';
}
function displayProvider(result) {
  if (!result.error) {
    activeModel = result.model;
    availableModels = result.models || [];
    savedReserve = result.reserveModel || '';
    usageLimit.value = result.limitUSD ?? '';
    providerHasKey = result.hasKey ?? result.mode === 'key';
    provider.value = result.mode;
    displayProviderInput();
    byId('model').textContent = 'Активная модель · ' + activeModel;
    byId('save-provider').textContent = result.persistent ? 'Сохранить в Сейфе' : 'Применить до перезагрузки';
    byId('provider-key-status').textContent = !providerHasKey ? 'Ключ не загружен.'
      : result.persistent ? 'Ключ сохранён в Сейфе.' : 'Ключ загружен на текущий сеанс.';
    byId('verify-provider').disabled = checkingProvider || !providerHasKey;
    byId('provider-check').hidden = true;
    enterWhenReady();
  }
  return result;
}
byId('verify-provider').addEventListener('click', async () => {
  const button = byId('verify-provider');
  const result = byId('provider-check');
  checkingProvider = true;
  button.disabled = true;
  result.hidden = false;
  result.textContent = 'Проверяем ключ и доступ к модели…';
  try {
    const check = await window.shell.verifyProvider();
    result.textContent = check.message || check.error;
  } catch {
    result.textContent = 'Не удалось запустить проверку ключа.';
  } finally {
    checkingProvider = false;
    button.disabled = !providerHasKey;
  }
});
provider.addEventListener('change', displayProviderInput);
modelChoice.addEventListener('change', () => displayReserve(reserveChoice.value || savedReserve));
setupAction('save-provider', async () => {
  const input = byId('provider-key');
  const key = input.value.trim();
  input.value = '';
  return displayProvider(await window.shell.setProvider(provider.value, key, {
    model: modelChoice.value, reserve: reserveChoice.value,
    limitUSD: usageLimit.value === '' ? null : Number(usageLimit.value),
  }));
});
setupAction('import-provider', async () => {
  const chosen = await chooseUsbFile('Выберите файл ключа OpenCode');
  if (!chosen) return chosen;
  const result = await window.shell.importProviderUsb(chosen.volume, chosen.name);
  return displayProvider(result);
});
const updateSummary = byId('update-summary');
const updateState = byId('update-state');
const updateInstall = byId('update-install');
const updateReboot = byId('update-reboot');

function paintUpdate(snapshot) {
  if (!snapshot || snapshot.error) {
    updateSummary.textContent = 'Обновление ANOS: ' + (snapshot?.error || 'статус недоступен.');
    updateInstall.hidden = true;
    updateReboot.hidden = true;
    return;
  }
  const active = snapshot.activeVersion ? 'v' + snapshot.activeVersion : 'неизвестно';
  updateSummary.textContent = 'Установлена ANOS ' + active;
  const check = snapshot.lastCheck || {};
  const available = check.status === 'available' && Number.isInteger(check.version) && check.version > snapshot.activeVersion;
  if (snapshot.candidateVersion && snapshot.runningVersion === snapshot.candidateVersion) {
    updateSummary.textContent = 'Загружена ANOS v' + snapshot.runningVersion + ' · ожидает подтверждения';
    updateInstall.hidden = true;
    updateReboot.hidden = true;
    updateState.textContent = 'Кандидат v' + snapshot.candidateVersion + ' загружен. Ждём готовности AI Shell — слот подтвердится автоматически, это может занять до пары минут.';
  } else if (snapshot.candidateVersion) {
    updateSummary.textContent += ' · кандидат v' + snapshot.candidateVersion + ' готов';
    updateInstall.hidden = true;
    updateReboot.hidden = false;
    updateState.textContent = 'Перезагрузите и введите PIN. При успешном запуске слот подтвердится, иначе вернётся ' + active + '.';
  } else if (available) {
    updateSummary.textContent += ' · доступно v' + check.version;
    updateInstall.hidden = false;
    updateInstall.textContent = 'Установить v' + check.version;
    updateReboot.hidden = true;
  } else {
    updateInstall.hidden = true;
    updateReboot.hidden = true;
    if (check.status === 'current') updateState.textContent = 'Обновлений нет.';
    else if (check.status === 'unconfigured') updateState.textContent = 'Источник обновлений не настроен.';
    else if (!updateState.dataset.busy) updateState.textContent = '';
  }
  if (!snapshot.candidateVersion && !available) updateState.textContent = check.status === 'unconfigured' ? 'Источник обновлений не настроен.' : (check.status === 'current' ? 'Обновлений нет.' : (check.status === 'available' ? '' : 'Проверьте обновления.'));
}
async function refreshUpdate() {
  const snapshot = await window.shell.updateStatus();
  paintUpdate(snapshot);
}
window.shell.updateStatus().then(paintUpdate).catch(() => paintUpdate({ error: 'Служба обновлений не ответила.' }));
// confirm runs asynchronously after chat-ready; refresh so the block does not stay at the old active version.
setInterval(() => {
  if (document.visibilityState === 'visible' && !updateState.dataset.busy) {
    refreshUpdate().catch(() => {});
  }
}, 2000);
byId('update-check').addEventListener('click', async event => {
  const button = event.currentTarget;
  button.disabled = true;
  updateState.dataset.busy = '1';
  updateState.textContent = 'Проверяю обновления…';
  try {
    const result = await window.shell.updateCheck();
    if (result?.error) { updateState.textContent = result.error; }
    else { paintUpdate(result); updateState.textContent = result.message || updateState.textContent; }
  } catch { updateState.textContent = 'Проверка обновлений не удалась.'; }
  finally { delete updateState.dataset.busy; button.disabled = false; }
});
updateInstall.addEventListener('click', async () => {
  updateInstall.disabled = true;
  updateState.dataset.busy = '1';
  updateState.textContent = 'Скачиваю и устанавливаю обновление…';
  try {
    const result = await window.shell.updateInstall();
    if (result?.error) updateState.textContent = result.error;
    else { paintUpdate(result); if (!result.candidateVersion) updateState.textContent = result.message || updateState.textContent; }
  } catch { updateState.textContent = 'Не удалось установить обновление.'; }
  finally { delete updateState.dataset.busy; updateInstall.disabled = false; }
});
updateReboot.addEventListener('click', async () => {
  updateReboot.disabled = true;
  updateState.textContent = 'Перезагрузка…';
  await window.shell.updateReboot();
});
function keepSettings() {
  allowAutoEntry = false;
  automaticEntry = false;
}
for (const id of ['provider', 'model-choice', 'reserve-model', 'usage-limit', 'provider-key', 'subscription', 'save-provider', 'import-provider',
  'verify-provider', 'connect-vpn', 'import-vpn', 'disconnect-vpn', 'update-check', 'update-install', 'update-reboot']) {
  byId(id).addEventListener('focus', keepSettings);
  byId(id).addEventListener('click', keepSettings);
}
for (const id of ['wifi-password', 'ssid']) {
  byId(id).addEventListener('focus', () => { wifiEditing = true; });
}
byId('ui-language').addEventListener('change', async event => {
  const language = event.currentTarget.value;
  const result = await window.shell.setLanguage(language).catch(() => null);
  if (!result || result.error) { setupMessage.textContent = result?.error || 'Не удалось изменить язык.'; return; }
  window.location.reload();
});
const stateGuardSummary = byId('state-guard-summary');
const stateGuardPreserve = byId('state-guard-preserve');
const stateGuardMessage = byId('state-guard-message');
const stateGuardRestore = byId('state-guard-restore');
function paintStateGuard(status) {
  stateGuardPreserve.checked = status?.preserveCustomizations === true;
  const record = status?.record;
  if (!record) {
    stateGuardSummary.textContent = 'Сохранённых пользовательских версий системных файлов пока нет.';
    stateGuardRestore.hidden = true;
    stateGuardMessage.textContent = '';
    return;
  }
  const files = Array.isArray(record.files) ? record.files : [];
  const versions = 'v' + record.from + ' → v' + record.to;
  if (record.applied && record.backup) {
    stateGuardSummary.textContent = 'Сохранена ваша версия системных файлов (' + versions + '): ' + files.join(', ');
    stateGuardRestore.hidden = !files.length;
  } else if (record.preserved) {
    stateGuardSummary.textContent = 'Ваши изменённые системные файлы оставлены после обновления (' + versions + ').';
    stateGuardRestore.hidden = true;
  } else {
    stateGuardSummary.textContent = 'Сохранённых пользовательских версий системных файлов пока нет.';
    stateGuardRestore.hidden = true;
  }
}
async function refreshStateGuard() {
  if (typeof window.shell.stateGuardStatus !== 'function') return;
  try { paintStateGuard(await window.shell.stateGuardStatus()); } catch {}
}
stateGuardPreserve.addEventListener('change', async () => {
  const wanted = stateGuardPreserve.checked;
  const result = await window.shell.setStateGuardPolicy(wanted).catch(() => null);
  if (!result || result.error) {
    stateGuardPreserve.checked = !wanted;
    stateGuardMessage.textContent = 'Не удалось изменить настройку кастомизации.';
    return;
  }
  stateGuardMessage.textContent = wanted
    ? 'Кастомизация включена: при следующем обновлении ваши системные файлы останутся в работе.'
    : 'Кастомизация выключена: обновление применится автоматически, изменённые системные файлы будут сохранены в резерв.';
});
stateGuardRestore.addEventListener('click', async () => {
  stateGuardRestore.disabled = true;
  const result = await window.shell.restoreStateGuard().catch(() => null);
  if (!result || result.error) {
    stateGuardMessage.textContent = result?.error || 'Не удалось восстановить мою версию.';
  } else {
    stateGuardMessage.textContent = 'Файлы восстановлены. Перезагрузите ANOS.';
    stateGuardPreserve.checked = true;
  }
  stateGuardRestore.disabled = false;
});
settings.addEventListener('click', () => {
  keepSettings();
  displaySetup(setup.hidden);
  if (!setup.hidden) refreshNetwork();
});
byId('close-setup').addEventListener('click', () => {
  keepSettings();
  displaySetup(false);
});
byId('refresh').addEventListener('click', refreshNetwork);

function displayUsage(info) {
  const count = new Intl.NumberFormat('ru');
  const money = new Intl.NumberFormat('ru', { maximumFractionDigits: 9 });
  const total = info.pricedRequests ? money.format(info.costUSD) + ' USD' : 'стоимость пока не получена';
  usageInfo.textContent = [
    'Расход за сеанс',
    'запросов ' + count.format(info.requests),
    'токены ' + count.format(info.input) + ' вх. / ' + count.format(info.output) + ' вых.',
    total,
    info.partialCost || info.partialTokens ? 'часть данных не получена' : '',
    info.limitReached ? 'достигнут порог расхода' : '',
  ].filter(Boolean).join(' · ');
}
usageButton.addEventListener('click', async () => {
  usageVisible = !usageVisible;
  usageInfo.hidden = !usageVisible;
  usageButton.setAttribute('aria-expanded', String(usageVisible));
  if (usageVisible) displayUsage(await window.shell.usageStatus());
});

displaySetup(true);
void loadUiLocale();
void refreshStateGuard();
window.shell.videoStatus().then(result => {
    byId('video-status').textContent = result?.status === 'hardware'
      ? 'Видео H.264 · аппаратное ускорение работает'
      : result?.status === 'software'
        ? 'Предупреждение: видео декодируется процессором. Воспроизведение может замедлять устройство.'
        : 'Аппаратное ускорение H.264 не подтверждено. Проверьте драйвер в диагностике.';
}).catch(() => {
    byId('video-status').textContent = 'Не удалось проверить аппаратное ускорение H.264.';
});
window.shell.providerStatus().then(displayProvider).catch(() => {
  byId('model').textContent = 'Не удалось определить активную модель.';
});
const initialNetwork = new URLSearchParams(location.search).get('network');
if (initialNetwork) displayNetwork(JSON.parse(initialNetwork));
refreshNetwork();
setInterval(() => {
  if (!ready) refreshNetwork();
}, 1500);

requestAnimationFrame(() => requestAnimationFrame(async () => {
  const inputReadyMs = performance.now();
  const paint = await new Promise(resolve => {
    let timer;
    const observer = new PerformanceObserver(list => {
      const entry = list.getEntries().find(item => item.name === 'first-contentful-paint');
      if (entry) { clearTimeout(timer); observer.disconnect(); resolve(entry); }
    });
    observer.observe({ type: 'paint', buffered: true });
    timer = setTimeout(() => { observer.disconnect(); resolve(null); }, 1000);
  });
  window.shell.reportStartup({
    firstContentfulPaintMs: paint?.startTime ?? null,
    inputReadyMs,
    rendererNowMs: performance.now(),
    chatEnabled: !send.disabled,
  }).catch(() => {});
}));
