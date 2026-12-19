'use strict';

const { execFile, spawn } = require('node:child_process');
const { randomUUID } = require('node:crypto');
const { once } = require('node:events');
const { platform } = process;
const { closeSync, constants, existsSync, fstatSync, mkdtempSync, openSync, readdirSync, readFileSync,
  readlinkSync, readSync, rmSync, writeFileSync } = require('node:fs');
const { networkInterfaces } = require('node:os');
const { basename, join } = require('node:path');
const { promisify } = require('node:util');
const { readVaultState, writeVaultState } = require('./vault-state.cjs');

const exec = promisify(execFile);
const gateway = 'https://opencode.ai/inference/openai/v1/chat/completions';
const proxyPort = '12334';
const hiddifyProxy = 'http://127.0.0.1:' + proxyPort;
const hiddify = process.env.ANOS_HIDDIFY || '/opt/anos/bin/hiddify-core';
const nmcli = '/usr/bin/nmcli';
const subscriptionLimit = 65_536;

function splitFields(line) {
  return [...line.matchAll(/((?:\\.|[^:\\])*)(?::|$)/g)]
    .filter(match => match[0])
    .map(match => match[1].replace(/\\([\\:])/g, '$1'));
}

async function nm(...args) {
  const { stdout } = await exec(nmcli, args, {
    env: { ...process.env, LANG: 'C', LC_ALL: 'C' }, timeout: 36_000, killSignal: 'SIGKILL', maxBuffer: 128 * 1024,
  });
  return stdout.trimEnd().split('\n').filter(Boolean).map(splitFields);
}

function readLink(path) {
  try { return readFileSync(path, 'utf8').trim(); } catch { return ''; }
}

function wifiRadio() {
  if (!existsSync('/sys/class/rfkill')) return '';
  const devices = readdirSync('/sys/class/rfkill').map(name => join('/sys/class/rfkill', name))
    .filter(path => readLink(join(path, 'type')) === 'wlan');
  if (devices.some(path => readLink(join(path, 'hard')) === '1')) return 'hardware';
  return devices.some(path => readLink(join(path, 'soft')) === '1') ? 'software' : '';
}

function wifiHardwareStatus() {
  const pci = '/sys/bus/pci/devices';
  if (!existsSync(pci)) return '';
  const adapters = readdirSync(pci).map(name => join(pci, name))
    .filter(path => /^0x0280/.test(readLink(join(path, 'class'))));
  if (!adapters.length) return 'На шине PCI Wi-Fi-адаптер не виден.';
  return adapters.map(path => {
    const vendor = readLink(join(path, 'vendor')).slice(2);
    const device = readLink(join(path, 'device')).slice(2);
    const id = vendor + ':' + device;
    let driver;
    try { driver = basename(readlinkSync(join(path, 'driver'))); } catch {}
    if (driver) return 'PCI ' + id + ' · драйвер ' + driver + ' привязан.';
    if (id === '168c:002e') {
      return 'PCI ' + id + ' · драйвер ath9k ' +
        (existsSync('/sys/module/ath9k') ? 'загружен, но карта не привязана.' : 'не загружен.');
    }
    return 'PCI ' + id + ' · драйвер не привязан.';
  }).join(' ');
}

function readUsbFile(filePath, maxBytes) {
  if (typeof filePath !== 'string' || !filePath) throw new Error('Файл не выбран.');
  let descriptor;
  try {
    descriptor = openSync(filePath,
      constants.O_RDONLY | constants.O_NOFOLLOW | constants.O_NONBLOCK);
  } catch {
    throw new Error('Не удалось открыть выбранный файл. Выберите файл на подключённой USB-флешке.');
  }
  try {
    const file = fstatSync(descriptor);
    if (!file.isFile() || file.size > maxBytes) throw new Error('Проверьте размер и формат выбранного файла.');
    const buffer = Buffer.alloc(file.size);
    if (readSync(descriptor, buffer) !== file.size) throw new Error('Не удалось прочитать выбранный файл.');
    return buffer.toString('utf8');
  } finally {
    closeSync(descriptor);
  }
}

function snapshotLinks() {
  const addressesByInterface = networkInterfaces();
  const interfaces = Object.entries(addressesByInterface).filter(([, addresses]) => addresses.some(
    address => !address.internal && !/^(?:169\.254\.|fe80:)/i.test(address.address)));
  const connected = new Set(interfaces.map(([name]) => name));
  const names = platform === 'linux' ? readdirSync('/sys/class/net') : [];
  const devices = { ethernet: [], wifi: [] };
  for (const name of names) {
    const path = join('/sys/class/net', name);
    if (existsSync(join(path, 'wireless')) || existsSync(join(path, 'phy80211'))) devices.wifi.push(name);
    else if (existsSync(join(path, 'device')) && readLink(join(path, 'type')) === '1') devices.ethernet.push(name);
  }
  const label = (list, disconnected) => {
    if (list.some(name => connected.has(name))) return 'Подключён';
    if (list.some(name => readLink(join('/sys/class/net', name, 'carrier')) === '1')) return 'Ожидание сетевого адреса';
    return list.length ? disconnected : 'Устройство не найдено';
  };
  const sshAddress = existsSync('/etc/anos-ssh/sshd_config')
    ? devices.ethernet.flatMap(name => addressesByInterface[name] || [])
      .find(address => address.family === 'IPv4' && /^192\.168\.50\./.test(address.address))?.address || ''
    : undefined;
  return {
    ethernet: label(devices.ethernet, 'Кабель не подключён'),
    wifi: label(devices.wifi, 'Не подключён'),
    wifiConnected: devices.wifi.some(name => connected.has(name)),
    link: connected.size > 0,
    sshAddress,
  };
}

function createSetup(runtime, probeSession, externalProxy, vault) {
  let vpn = null;
  let usingHiddify = false;
  let scan = new Map();
  let pendingCheck;

  function snapshot() {
    return {
      ...snapshotLinks(), hiddifyAvailable: existsSync(hiddify),
      vpn: externalProxy ? 'Внешний прокси' : vpn ? 'Запущен' : usingHiddify ? 'Остановлен' : 'Не настроен',
    };
  }

  const proxy = () => usingHiddify ? hiddifyProxy : externalProxy;

  async function testConnection(signal) {
    const network = snapshot();
    if (!network.link && !proxy()) return { ...network, ready: false, message: 'Устройство не получило сетевой адрес.' };
    try {
      await probeSession.setProxy(proxy()
        ? { mode: 'fixed_servers', proxyRules: proxy() } : { mode: 'direct' });
      await probeSession.closeAllConnections();
      const response = await probeSession.fetch(gateway, {
        method: 'HEAD', credentials: 'omit', cache: 'no-store', redirect: 'manual',
        signal,
      });
      const ready = response.status < 500 && ![403, 407, 451].includes(response.status);
      return {
        ...network, ready,
        message: ready ? 'Сервер OpenCode отвечает. Модель и ключ проверяются при запросе.'
          : 'Сервер OpenCode вернул HTTP ' + response.status + '.',
      };
    } catch {
      return {
        ...network, ready: false,
        message: usingHiddify ? 'Связь с OpenCode через Hiddify не установлена.'
          : 'OpenCode недоступен. Проверьте сеть или подключите Hiddify.',
      };
    }
  }

  function check() {
    if (!pendingCheck) {
      const controller = new AbortController();
      let timeout;
      const deadline = new Promise(resolve => {
        timeout = setTimeout(() => {
          controller.abort();
          resolve({ ...snapshot(), ready: false, message: 'Сервер OpenCode не ответил на проверку подключения.' });
        }, 8000);
      });
      pendingCheck = Promise.race([testConnection(controller.signal), deadline]).finally(() => {
        clearTimeout(timeout);
        pendingCheck = undefined;
      });
    }
    return pendingCheck;
  }

  async function listWifi() {
    scan.clear();
    if (platform !== 'linux' || !existsSync(nmcli)) throw new Error('Служба Wi-Fi недоступна.');
    const radio = wifiRadio();
    if (radio === 'hardware') throw new Error('Wi-Fi выключен аппаратно. Включите беспроводную связь на ноутбуке.');
    const devices = await nm('-t', '-f', 'DEVICE,TYPE,STATE', 'device', 'status');
    if (!devices.some(([, type]) => type === 'wifi')) {
      const hardware = wifiHardwareStatus();
      throw new Error(['NetworkManager не обнаружил адаптер Wi-Fi.', hardware].filter(Boolean).join(' '));
    }
    if (devices.filter(([, type]) => type === 'wifi').every(([, , state]) => state === 'unmanaged')) {
      throw new Error('Адаптер Wi-Fi обнаружен, но NetworkManager им не управляет.');
    }
    const [[enabled] = []] = await nm('radio', 'wifi');
    if (radio === 'software' || enabled === 'disabled') await nm('radio', 'wifi', 'on');
    const rows = await nm('--wait', '12', '-t', '-f', 'SSID,BSSID,SECURITY,DEVICE', 'device', 'wifi', 'list', '--rescan', 'yes');
    scan = new Map(rows.filter(([name, bssid, , device]) => name && bssid && device)
      .map(([name, bssid, security, device]) => [bssid, { name, bssid, security, device }]));
    return [...scan.values()].map(({ name, bssid, security }) => ({ name, bssid, security }));
  }

  async function connectWifi(bssid, password, user, remember = true) {
    const entry = scan.get(bssid);
    if (!entry || typeof password !== 'string' || password.length > 64 || /[\r\n\0]/.test(password)) {
      throw new Error('Проверьте выбранную сеть и пароль.');
    }
    const security = entry.security || '';
    const open = !security || security === '--';
    if (!open && (!/WPA[23]?/.test(security) || /802\.1X|EAP|OWE/.test(security))) {
      throw new Error('Поддерживаются открытые сети и Wi-Fi с личным паролем WPA2/WPA3.');
    }
    if (!open && password.length < 8) throw new Error('Пароль Wi-Fi должен содержать минимум 8 знаков.');
    const uuid = randomUUID();
    const workspace = mkdtempSync(join(runtime, 'wifi-'));
    const auth = join(workspace, 'secret');
    const config = ['connection.uuid', uuid, 'connection.permissions', 'user:' + user, 'connection.autoconnect', 'no'];
    if (!open) {
      config.push('wifi-sec.key-mgmt', /WPA3/.test(security) && !/WPA2/.test(security) ? 'sae' : 'wpa-psk', 'wifi-sec.psk-flags', '2');
      writeFileSync(auth, '802-11-wireless-security.psk:' + password + '\n', { mode: 0o600 });
    }
    try {
      await nm('connection', 'add', 'save', 'no', 'type', 'wifi', 'con-name', 'ANOS-' + uuid,
        'ifname', entry.device, 'ssid', entry.name, ...config);
      await nm('--wait', '25', 'connection', 'up', 'uuid', uuid, 'ap', entry.bssid, ...(open ? [] : ['passwd-file', auth]));
      if (remember) writeVaultState(vault, 'wifi.json', { ssid: entry.name, security, password });
    } catch {
      await nm('connection', 'delete', 'uuid', uuid).catch(() => {});
      throw new Error('Подключение Wi-Fi не удалось. Проверьте пароль и разрешения.');
    } finally {
      rmSync(workspace, { recursive: true, force: true });
    }
  }

  async function disconnect() {
    const process = vpn;
    usingHiddify = false;
    if (process && process.exitCode === null) {
      const closed = once(process, 'close');
      process.kill('SIGKILL');
      await closed.catch(() => {});
    }
  }

  async function connectVpn(subscription, remember = true) {
    if (!existsSync(hiddify)) throw new Error('Hiddify Core отсутствует в этой сборке.');
    if (typeof subscription !== 'string') throw new Error('Укажите ссылку Hiddify.');
    subscription = subscription.trim();
    if (Buffer.byteLength(subscription) > subscriptionLimit || /[\s\x00-\x1f\x7f]/.test(subscription)) {
      throw new Error('Вставьте одну ссылку из Hiddify.');
    }
    let url;
    try { url = new URL(subscription); } catch {}
    if (!url || !['https:', 'vless:', 'vmess:', 'trojan:', 'ss:', 'hysteria2:', 'hy2:', 'tuic:'].includes(url.protocol)) {
      throw new Error('Вставьте HTTPS-ссылку на подписку или ссылку на сервер Hiddify.');
    }
    if (vpn) throw new Error('Сначала отключите прежний профиль Hiddify.');
    if (remember) writeVaultState(vault, 'vpn.json', subscription);
    usingHiddify = true;
    const directory = mkdtempSync(join(runtime, 'hiddify-'));
    const profile = join(directory, 'subscription.txt');
    writeFileSync(profile, subscription + '\n', { mode: 0o600 });
    const child = spawn(hiddify, ['-D', directory, 'run', '-c', profile, '--in-proxy-port', proxyPort], {
      env: { PATH: process.env.PATH, HOME: directory, TMPDIR: directory }, stdio: 'ignore',
    });
    vpn = child;
    const clean = () => {
      if (vpn === child) vpn = null;
      rmSync(directory, { recursive: true, force: true });
    };
    child.once('error', clean);
    child.once('close', clean);
  }
  async function restore(user) {
    if (!vault) return;
    const savedWifi = readVaultState(vault, 'wifi.json', null);
    const savedVpn = readVaultState(vault, 'vpn.json', null);
    // Keep requests on the configured proxy while Wi-Fi and Hiddify come back.
    if (savedVpn) usingHiddify = true;
    if (savedWifi && !snapshotLinks().wifiConnected) {
      try {
        const networks = await listWifi();
        const match = networks.find(network => network.name === savedWifi.ssid &&
          (network.security || '') === savedWifi.security);
        if (match) await connectWifi(match.bssid, savedWifi.password, user, false);
      } catch {
        // The user can reconnect from the network screen.
      }
    }
    if (savedVpn && !vpn) await connectVpn(savedVpn, false);
  }

  return {
    check, listWifi, connectWifi, connectVpn, proxy, restore,
    disconnect,
    forgetVpn: async () => {
      await disconnect();
      writeVaultState(vault, 'vpn.json', null);
    },
    initialStatus: () => ({ ...snapshot(), ready: false, message: snapshotLinks().link ? 'Проверка подключения к OpenCode…' : 'Нет сети. Подключите кабель или выберите Wi-Fi.' }),
    importVpn: filePath => connectVpn(readUsbFile(filePath, subscriptionLimit)),
    readOpenCodeKey: filePath => readUsbFile(filePath, 1024).trim(),
  };
}

module.exports = { createSetup, snapshotLinks, splitFields };
