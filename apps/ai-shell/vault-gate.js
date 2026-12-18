'use strict';

const form = document.querySelector('#vault-form');
const status = document.querySelector('#status');
const pin = document.querySelector('#pin');
const repeat = document.querySelector('#repeat');
const submit = document.querySelector('#submit');
const retry = document.querySelector('#retry');
const details = document.querySelector('#vault-reset');
const confirm = document.querySelector('#confirm');
const reset = document.querySelector('#reset');
const network = document.querySelector('#network');
const networkSummary = document.querySelector('#network-summary');
const wifiStatus = document.querySelector('#wifi-status');
const wifiScan = document.querySelector('#wifi-scan');
const wifiForm = document.querySelector('#wifi-form');
const wifiNetworks = document.querySelector('#wifi-network');
const wifiPassword = document.querySelector('#wifi-password');
const wifiPasswordLabel = document.querySelector('#wifi-password-label');
const wifiConnect = document.querySelector('#wifi-connect');
const bootLog = document.querySelector('#boot-log');
const bootLogStatus = document.querySelector('#boot-log-status');
const bootLogEvents = document.querySelector('#boot-log-events');
const bootLogRefresh = document.querySelector('#boot-log-refresh');
const bootEventLabels = {
  starting: 'Запуск', started: 'Запущено', 'start-failed': 'Ошибка запуска',
  failed: 'Сбой', restart: 'Назначен перезапуск', stopped: 'Остановлено',
};
let state;
let busy = false;
let firstNetworkStatus = true;
let networkConnected = false;

function setBusy(value) {
  busy = value;
  for (const control of [submit, reset, retry, wifiScan, wifiNetworks, wifiPassword, wifiConnect, bootLogRefresh]) {
    control.disabled = value;
  }
}

async function loadBootLog() {
  if (busy) return;
  setBusy(true);
  bootLogEvents.replaceChildren();
  bootLogEvents.hidden = true;
  bootLogStatus.textContent = 'Читаем журнал загрузки…';
  try {
    const result = await window.vault.bootLog();
    if (result.error) {
      bootLogStatus.textContent = result.error;
      return;
    }
    for (const { unit, kind, ms } of result.events) {
      const event = document.createElement('li');
      event.textContent = (ms / 1000).toFixed(2) + ' с · ' + unit + ' · ' + bootEventLabels[kind];
      bootLogEvents.append(event);
    }
    bootLogEvents.hidden = result.events.length === 0;
    bootLogStatus.textContent = bootLogEvents.hidden
      ? 'События текущей загрузки пока отсутствуют.' : 'События текущей загрузки. Время от запуска системы.';
  } catch {
    bootLogStatus.textContent = 'Журнал загрузки недоступен.';
  } finally {
    setBusy(false);
  }
}

bootLog.addEventListener('toggle', () => { if (bootLog.open) void loadBootLog(); });
bootLogRefresh.addEventListener('click', loadBootLog);

function showNetworkStatus(result) {
  networkConnected = result.link === true;
  networkSummary.textContent = networkConnected ? 'Настройки сети' : 'Нет сети · Настройки Wi-Fi';
  if (firstNetworkStatus) {
    if (!networkConnected) network.open = true;
    firstNetworkStatus = false;
    requestAnimationFrame(() => requestAnimationFrame(() => {
      void window.vault.networkPaint(networkConnected).catch(() => {});
    }));
    // Резервная метка: первый кадр мог ещё не состояться (окно gate не отрисовано),
    // тогда rAF не сработает. Основной обработчик пишет файл один раз (flag 'wx'),
    // поэтому повторный вызов безопасен.
    setTimeout(() => {
      void window.vault.networkPaint(networkConnected).catch(() => {});
    }, 1500);
  }
}

async function refreshNetwork() {
  try {
    const result = await window.vault.network('status');
    if (!result.error) showNetworkStatus(result);
  } catch {
    networkSummary.textContent = 'Настройки сети';
  }
}

function showPasswordField() {
  const security = wifiNetworks.selectedOptions[0]?.dataset.security;
  const secured = Boolean(security && security !== '--');
  wifiPassword.hidden = wifiPasswordLabel.hidden = !secured;
  wifiPassword.required = secured;
  wifiPassword.value = '';
}

wifiNetworks.addEventListener('change', showPasswordField);
wifiScan.addEventListener('click', async () => {
  if (busy) return;
  setBusy(true);
  wifiForm.hidden = true;
  wifiNetworks.replaceChildren();
  wifiStatus.textContent = 'Ищем сети Wi-Fi…';
  try {
    const result = await window.vault.network('scan');
    if (result.error) {
      wifiStatus.textContent = result.error;
      return;
    }
    for (const { name, bssid, security } of result.networks) {
      const option = new Option(name, bssid);
      option.dataset.security = security || '';
      wifiNetworks.add(option);
    }
    wifiForm.hidden = wifiNetworks.length === 0;
    wifiStatus.textContent = wifiForm.hidden ? 'Сети Wi-Fi не найдены.' : 'Выберите сеть.';
    showPasswordField();
  } catch {
    wifiStatus.textContent = 'Не удалось найти сети Wi-Fi.';
  } finally {
    setBusy(false);
  }
});

wifiForm.addEventListener('submit', async event => {
  event.preventDefault();
  if (busy || !wifiNetworks.value) return;
  const password = wifiPassword.value;
  wifiPassword.value = '';
  setBusy(true);
  wifiStatus.textContent = 'Подключаем Wi-Fi…';
  try {
    const result = await window.vault.network('connect', wifiNetworks.value, password);
    if (result.error) {
      wifiStatus.textContent = result.error;
      return;
    }
    showNetworkStatus(result);
    wifiStatus.textContent = result.wifiConnected ? 'Wi-Fi подключён.' : 'Ожидаем сетевой адрес.';
    wifiForm.hidden = true;
  } catch {
    wifiStatus.textContent = 'Не удалось подключить Wi-Fi.';
  } finally {
    setBusy(false);
  }
});

function render(result) {
  if (result.state === 'open') return;
  state = result.state || state;
  const enrolling = state === 'new';
  form.hidden = !state;
  retry.hidden = Boolean(state);
  details.hidden = state !== 'locked';
  if (details.hidden) details.open = false;
  repeat.required = enrolling;
  repeat.hidden = !enrolling;
  document.querySelector('#repeat-label').hidden = !enrolling;
  submit.textContent = enrolling ? 'Создать Сейф' : 'Открыть Сейф';
  status.textContent = result.error || (enrolling
    ? 'Задайте PIN от 10 до 32 цифр. Используйте случайную последовательность.'
    : 'Введите PIN, чтобы открыть AI Shell.');
  if (result.retry) status.textContent = 'Повторите попытку через ' + result.retry + ' с.';
  if (state && !network.contains(document.activeElement) && !bootLog.contains(document.activeElement)) pin.focus();
}

async function request(payload) {
  if (busy) return;
  setBusy(true);
  status.textContent = 'Подождите…';
  try {
    render(await window.vault.request(payload));
  } catch {
    render({ error: 'Служба Сейфа не отвечает.' });
  } finally {
    setBusy(false);
  }
}

form.addEventListener('submit', event => {
  event.preventDefault();
  if (busy) return;
  const value = pin.value;
  const matches = value === repeat.value;
  pin.value = repeat.value = '';
  if (state === 'new' && !matches) {
    status.textContent = 'Введённые PIN не совпадают.';
    pin.focus();
    return;
  }
  void request({ action: state === 'new' ? 'enroll' : 'unlock', pin: value });
});
reset.addEventListener('click', () => {
  if (confirm.value !== 'УДАЛИТЬ СЕЙФ') {
    confirm.focus();
    return;
  }
  confirm.value = '';
  void request({ action: 'reset', confirmation: 'УДАЛИТЬ СЕЙФ' });
});
retry.addEventListener('click', () => void request({ action: 'status' }));
void refreshNetwork();
void request({ action: 'status' });
window.setInterval(refreshNetwork, 1500);
// SEC-16 не ослабляется: PIN по-прежнему обязателен для unlock; экран лишь
// отражает уже открытый Сейф (например, разблокированный лабораторией по SSH)
// и сам закрывается в основную оболочку. request() сам защищён флагом busy.
// Тихий опрос: не трогает форму и статус, чтобы не мешать ручному вводу PIN.
// При уже открытом Сейфе основной процесс сам завершает экран (app.exit).
window.setInterval(async () => {
  if (busy) return;
  try {
    await window.vault.request({ action: 'status' });
  } catch {
    // Служба Сейфа недоступна — экран остаётся, пользователь может повторить.
  }
}, 1500);
