'use strict';

const { WebContentsView, session } = require('electron');
const { setTimeout: delay } = require('node:timers/promises');
const { origin, youtubeURL, youtubeResults, resultsScript } = require('./youtube.cjs');

function isYouTube(value) {
  const url = webUrl(value);
  return url?.origin === origin && ['/', '/results', '/watch'].includes(url.pathname);
}

function webUrl(value) {
  try {
    const url = new URL(value);
    return ['https:', 'http:'].includes(url.protocol) && !url.username && !url.password ? url : null;
  } catch {
    return null;
  }
}

function siteCommand(prompt) {
  const command = /^(?:открой(?:те)?|open)\s+(?:(сайт|website)\s+)?/iu.exec(prompt);
  if (!command) return undefined;
  const target = prompt.slice(command[0].length).trim().replace(/\.$/u, '');
  if (!command[1] && (!/\.|:/.test(target) || /\s/u.test(target))) return undefined;
  if (/\s|[\\\u0000-\u001f]/u.test(target)) return null;
  const url = webUrl(/^[a-z][a-z\d+.-]*:\/\//i.test(target) ? target : 'https://' + target);
  return url?.hostname.includes('.') ? url : null;
}

function createWebTabs(win, focus, changed, onEscape, persistent = false) {
  const profiles = new Map();
  const tabs = new Map();
  let active;
  let nextId = 0;
  async function profile(host, proxy) {
    let profile = profiles.get(host);
    if (!profile) {
      const partition = session.fromPartition((persistent ? 'persist:' : '') + 'anos-web:' + host, { cache: !persistent });
      partition.setPermissionRequestHandler((_contents, _permission, respond) => respond(false));
      partition.setPermissionCheckHandler(() => false);
      partition.on('will-download', event => event.preventDefault());
      profile = { partition, proxy: null };
      profiles.set(host, profile);
    }
    if (profile.proxy !== proxy) {
      await profile.partition.setProxy(proxy ? { mode: 'fixed_servers', proxyRules: proxy } : { mode: 'direct' });
      await profile.partition.closeAllConnections();
      profile.proxy = proxy;
    }
    return profile.partition;
  }

  function navigationState(current) {
    const history = current?.view?.webContents?.navigationHistory;
    return {
      canGoBack: Boolean(history?.canGoBack()),
      canGoForward: Boolean(history?.canGoForward()),
      canReload: Boolean(current),
    };
  }

  function state() {
    const current = tabs.get(active);
    return { active, tabs: [...tabs].map(([id, tab]) => ({ id, label: tab.label })),
      ...navigationState(current),
      youtubeControl: current?.youtube && isYouTube(current.view.webContents.getURL()) ? current.allowed : null };
  }

  function select(id) {
    if (id !== undefined && !tabs.has(id)) return;
    active = id;
    changed(state());
  }

  function close(id) {
    const tab = tabs.get(id);
    if (!tab) return;
    tabs.delete(id);
    win.contentView.removeChildView(tab.view);
    tab.view.webContents.close();
    if (active === id) active = [...tabs.keys()].at(-1);
    changed(state());
  }

  async function open(url, signal, proxy, youtube = false) {
    if (tabs.size >= 5) return { status: 'Открыто пять сайтов. Закройте одну из вкладок.' };
    const partition = await profile(url.hostname, proxy);
    signal.throwIfAborted();
    const id = ++nextId;
    const view = new WebContentsView({ webPreferences: {
      session: partition, sandbox: true, contextIsolation: true, nodeIntegration: false,
    }});
    const contents = view.webContents;
    const tab = { view, label: url.host, url: url.href, youtube, allowed: youtube, results: [] };
    const allowWeb = (event, details) => {
      if (!webUrl(details?.url || event.url || details)) event.preventDefault();
    };
    for (const event of ['will-navigate', 'will-frame-navigate', 'will-redirect']) contents.on(event, allowWeb);
    contents.setWindowOpenHandler(() => ({ action: 'deny' }));
    contents.on('did-start-navigation', (event, url, _inPage, isMainFrame) => {
      if (!tab.youtube || !(event.isMainFrame ?? isMainFrame)) return;
      tab.results = [];
      if (!isYouTube(event.url ?? url)) tab.allowed = false;
    });
    contents.on('did-navigate', (_event, target) => {
      tab.label = webUrl(target)?.host || url.host;
      const parsed = webUrl(target);
      if (parsed) tab.url = parsed.href;
      if (!isYouTube(target)) tab.allowed = false;
      changed(state());
    });
    contents.on('did-navigate-in-page', (_event, _target, isMainFrame) => {
      if (isMainFrame) changed(state());
    });
    contents.on('before-input-event', onEscape);
    win.contentView.addChildView(view);
    tabs.set(id, tab);
    focus();
    select(id);
    const cancel = () => close(id);
    signal.addEventListener('abort', cancel, { once: true });
    try {
      await contents.loadURL(url.href);
      signal.throwIfAborted();
      if (youtube && !isYouTube(contents.getURL())) return { status: 'YouTube перенаправил вкладку. Проверьте страницу вручную.' };
      return { text: 'Открыта вкладка ' + tab.label + '.', status: 'Сайт открыт' };
    } catch {
      close(id);
      signal.throwIfAborted();
      return { status: 'Сайт не загрузился. Проверьте адрес и подключение.' };
    } finally {
      signal.removeEventListener('abort', cancel);
    }
  }

  function youtubeTab() {
    const tab = tabs.get(active);
    if (!tab?.youtube || !tab.allowed || !isYouTube(tab.view.webContents.getURL())) {
      throw new Error('Включите управление в активной вкладке YouTube.');
    }
    return tab;
  }

  async function evaluateYoutube(tab, expression, signal) {
    signal.throwIfAborted();
    if (youtubeTab() !== tab) throw new Error('Вкладка изменилась.');
    const contents = tab.view.webContents;
    const expected = contents.getURL();
    if (!contents.debugger.isAttached()) contents.debugger.attach('1.3');
    let reply;
    try {
      const deadline = AbortSignal.any([signal, AbortSignal.timeout(4500)]);
      reply = await Promise.race([
        contents.debugger.sendCommand('Runtime.evaluate', {
          expression: `location.href === ${JSON.stringify(expected)} ? (${expression}) : null`,
          returnByValue: true, awaitPromise: true, userGesture: true,
        }),
        delay(4500, undefined, { signal: deadline }).then(() => { throw new Error('YouTube не ответил.'); }),
      ]);
    } finally {
      if (!contents.isDestroyed() && contents.debugger.isAttached()) contents.debugger.detach();
    }
    signal.throwIfAborted();
    if (youtubeTab() !== tab || contents.getURL() !== expected || reply.exceptionDetails) {
      throw new Error('Страница YouTube изменилась.');
    }
    return reply.result.value;
  }

  async function youtube(action, value, signal, proxy) {
    if (action === 'home' || action === 'search') {
      const report = await open(youtubeURL(action, value), signal, proxy, true);
      if (action === 'home' || report.status !== 'Сайт открыт') return report;
      value = undefined;
      action = 'results';
    }
    const tab = youtubeTab();
    const contents = tab.view.webContents;
    if (action === 'results') {
      if (new URL(contents.getURL()).pathname !== '/results') return { status: 'Сначала выполните поиск на YouTube.' };
      for (let attempt = 0; attempt < 8; attempt++) {
        tab.results = youtubeResults(await evaluateYoutube(tab, resultsScript, signal));
        if (tab.results.length) break;
        await delay(350, undefined, { signal });
      }
      return tab.results.length ? { results: tab.results, status: 'Результаты YouTube' }
        : { status: 'Вкладка YouTube открыта. Результаты пока не появились.' };
    }
    if (action === 'open-result') {
      const result = Number.isInteger(value) ? tab.results[value] : tab.results.find(row => row.id === value);
      if (!result || new URL(contents.getURL()).pathname !== '/results') return { status: 'Укажите номер из текущих результатов.' };
      const cancel = () => { if (!contents.isDestroyed()) contents.stop(); };
      signal.addEventListener('abort', cancel, { once: true });
      try {
        await contents.loadURL(youtubeURL('watch', result.id).href);
        signal.throwIfAborted();
        return isYouTube(contents.getURL()) ? { status: 'Ролик открыт', text: result.title } : { status: 'YouTube перенаправил вкладку.' };
      } finally {
        signal.removeEventListener('abort', cancel);
      }
    }
    if ((action === 'pause' || action === 'play') && new URL(contents.getURL()).pathname === '/watch') {
      // Управление идёт через API плеера YouTube. Состояния плеера:
      // 1 — воспроизведение, 2 — пауза, 3 — буферизация, -1 — не запущен.
      // После паузы плеер иногда переходит в -1, и playVideo() его не
      // поднимает: тогда ролик перезагружается по текущему ID.
      const expression = action === 'pause'
        ? `(async () => {
            const player = document.querySelector('#movie_player');
            const video = document.querySelector('#movie_player video') || document.querySelector('video');
            if (player && typeof player.pauseVideo === 'function') player.pauseVideo();
            else if (video) video.pause();
            else return false;
            await new Promise(resolve => setTimeout(resolve, 400));
            const state = player && typeof player.getPlayerState === 'function' ? player.getPlayerState() : null;
            return state === 2 || (state === null && Boolean(video && video.paused));
          })()`
        : `(async () => {
            const player = document.querySelector('#movie_player');
            const video = document.querySelector('#movie_player video') || document.querySelector('video');
            if (!player && !video) return false;
            const state = player && typeof player.getPlayerState === 'function' ? player.getPlayerState() : null;
            if (state === -1 || !(video && video.duration > 0)) {
              const id = new URL(location.href).searchParams.get('v');
              if (!id || typeof player?.loadVideoById !== 'function') return false;
              player.loadVideoById(id);
            } else if (typeof player?.playVideo === 'function') {
              player.playVideo();
            } else {
              try { await video.play(); } catch { return false; }
            }
            await new Promise(resolve => setTimeout(resolve, 1200));
            const after = player && typeof player.getPlayerState === 'function' ? player.getPlayerState() : null;
            const current = document.querySelector('#movie_player video') || document.querySelector('video');
            return after === 1 || after === 3 || (after === null && Boolean(current && !current.paused));
          })()`;
      return { status: await evaluateYoutube(tab, expression, signal)
        ? (action === 'pause' ? 'Пауза' : 'Воспроизведение продолжается')
        : 'Плеер ещё не готов. Проверьте вкладку YouTube.' };
    }
    return { status: 'Плеер доступен на странице выбранного ролика.' };
  }

  function snapshot() {
    return [...tabs.values()].map(tab => ({ url: tab.url, label: tab.label, youtube: tab.youtube }));
  }

  function goBack() {
    const history = tabs.get(active)?.view.webContents.navigationHistory;
    if (history?.canGoBack()) history.goBack();
  }

  function goForward() {
    const history = tabs.get(active)?.view.webContents.navigationHistory;
    if (history?.canGoForward()) history.goForward();
  }

  function reload() {
    const tab = tabs.get(active);
    if (tab) tab.view.webContents.reload();
  }

  return {
    open, select, close, youtube, state, snapshot, goBack, goForward, reload,
    enableYouTube(allowed) {
      const tab = tabs.get(active);
      if (!tab?.youtube || !isYouTube(tab.view.webContents.getURL())) return;
      tab.allowed = allowed === true;
      changed(state());
    },
    dispose: () => { for (const { view } of tabs.values()) view.webContents.close(); tabs.clear(); },
    layout(bounds, visible) {
      for (const [id, { view }] of tabs) {
        view.setBounds(bounds);
        view.setVisible(visible && active === id);
      }
    },
    get active() { return active !== undefined; },
  };
}

module.exports = { siteCommand, createWebTabs };
