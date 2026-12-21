/* ANOS — AI Terminal OS · логика страницы
   Без зависимостей: терминал загрузки, демонстрация AI Shell, подсветка карточек,
   синхронизация цепочки загрузки, копирование команд и командная палитра. */
(() => {
  'use strict';

  const LANG = document.documentElement.lang.startsWith('en') ? 'en' : 'ru';
  const reduced = window.matchMedia('(prefers-reduced-motion: reduce)').matches;
  const SPEED = reduced ? 0 : 1;
  const $ = (sel, root = document) => root.querySelector(sel);
  const $$ = (sel, root = document) => Array.from(root.querySelectorAll(sel));

  const DICT = {
    ru: {
      copied: 'Скопировано',
      copyFailed: 'Не удалось',
      stopped: 'Агент остановлен. Управление у вас.',
      confirmed: 'Подтверждено вами. Выполняю…',
      done: 'Готово.',
      boot: [
        ['<i>[0.00]</i> systemd-boot · ANOS', ''],
        ['<i>[0.42]</i> initrd: носитель ANOS найден', ''],
        ['<i>[0.61]</i> manifest.sig: подпись Ed25519 <b>✓</b>', ''],
        ['<i>[0.83]</i> root SHA-256 совпал · dm-verity', ''],
        ['<i>[1.20]</i> switch-root → read-only root', ''],
        ['<i>[1.48]</i> сеть: Wi-Fi подключён', ''],
        ['<i>[1.71]</i> OpenCode: сервер запущен', ''],
        ['<i>[1.90]</i> голосовой модуль: ru/en', ''],
        ['<i>[2.05]</i> ожидание PIN…', 'l--warn'],
        ['сейф открыт · LUKS2 · argon2id <b>✓</b>', 'l--ok'],
        ['состояние применено <b>✓</b>', 'l--ok'],
        ['AI Shell готов <b>✓</b>', 'l--ok']
      ],
      scenarios: {
        video: [
          { msg: 'user', text: 'Открой YouTube и найди обзор на последний Mac mini' },
          { msg: 'agent', text: 'Открываю YouTube и ищу обзор…' },
          { canvas: 'video' },
          { msg: 'agent', text: 'Готово. Показать обзор на холсте или открыть в новой вкладке?' }
        ],
        photos: [
          { msg: 'user', text: 'Собери таймлайн фото за месяц из моего облака и покажи дубли' },
          { msg: 'agent', text: 'Собрал 148 фото, нашёл 12 дублей. Отметьте лишние — удалю только после подтверждения.' },
          { canvas: 'photos' },
          { msg: 'agent', text: 'Отмечено 3 файла. Проверьте карточку: удаление в облаке необратимо.' },
          { canvas: 'confirmDelete' }
        ],
        pay: [
          { msg: 'user', text: 'Оплати присланный счёт (счёт.pdf)' },
          { msg: 'agent', text: 'Открываю банк и заполняю реквизиты. Пароль и код из СМС вводите сами — в этот момент я не смотрю на экран.' },
          { canvas: 'pay' },
          { msg: 'agent', text: 'Остановился на подтверждении. Дальше — за вами.' },
          { canvas: 'confirmPay' }
        ]
      },
      canvas: {
        videoTitle: 'youtube.com · результаты поиска',
        videoBody: '▶ обзор Mac mini · 12:41',
        photosTitle: 'Таймлайн · декабрь',
        photosSub: '148 фото из облака · 12 дублей · отмечено 3',
        payTitle: 'Платёжное поручение',
        payRows: [['Получатель', 'ООО «Ромашка»'], ['Сумма', '4 800 ₽'], ['Назначение', 'Оплата счёта №41'], ['Счёт', '40702 •••• 7731']],
        confirmPayTitle: 'Подтвердите платёж',
        confirmPayBody: 'Кому: ООО «Ромашка» · Сколько: 4 800 ₽ · Что: оплата счёта №41',
        confirmDeleteTitle: 'Удалить 3 файла в облаке?',
        confirmDeleteBody: 'Что: 3 дубликата · Где: ваше облако · Действие необратимо',
        confirmYes: 'Подтвердить',
        confirmNo: 'Отмена'
      },
      palette: [
        ['Идея', '#idea'], ['Что внутри', '#inside'], ['Загрузка', '#boot'], ['Архитектура диска', '#disk'],
        ['Безопасность', '#security'], ['Проверено на железе', '#evidence'], ['Сравнение', '#compare'],
        ['Требования', '#requirements'], ['Вопросы', '#faq'], ['Начать', '#get'],
        ['GitHub · abbakym-design/anos', 'https://github.com/abbakym-design/anos'],
        ['Релиз v0.1.0-alpha.3', 'https://github.com/abbakym-design/anos/releases/tag/v0.1.0-alpha.3'],
        ['docs/BUILD.md', 'https://github.com/abbakym-design/anos/blob/main/docs/BUILD.md'],
        ['docs/INSTALL.md', 'https://github.com/abbakym-design/anos/blob/main/docs/INSTALL.md'],
        ['docs/ARCHITECTURE.md', 'https://github.com/abbakym-design/anos/blob/main/docs/ARCHITECTURE.md'],
        ['GitHub Issues', 'https://github.com/abbakym-design/anos/issues']
      ]
    },
    en: {
      copied: 'Copied',
      copyFailed: 'Failed',
      stopped: 'Agent stopped. You are in control.',
      confirmed: 'Confirmed by you. Executing…',
      done: 'Done.',
      boot: [
        ['<i>[0.00]</i> systemd-boot · ANOS', ''],
        ['<i>[0.42]</i> initrd: ANOS carrier found', ''],
        ['<i>[0.61]</i> manifest.sig: Ed25519 signature <b>✓</b>', ''],
        ['<i>[0.83]</i> root SHA-256 matches · dm-verity', ''],
        ['<i>[1.20]</i> switch-root → read-only root', ''],
        ['<i>[1.48]</i> network: Wi-Fi connected', ''],
        ['<i>[1.71]</i> OpenCode: server started', ''],
        ['<i>[1.90]</i> voice module: ru/en', ''],
        ['<i>[2.05]</i> waiting for PIN…', 'l--warn'],
        ['vault unlocked · LUKS2 · argon2id <b>✓</b>', 'l--ok'],
        ['state applied <b>✓</b>', 'l--ok'],
        ['AI Shell ready <b>✓</b>', 'l--ok']
      ],
      scenarios: {
        video: [
          { msg: 'user', text: 'Open YouTube and find a review of the latest Mac mini' },
          { msg: 'agent', text: 'Opening YouTube and searching…' },
          { canvas: 'video' },
          { msg: 'agent', text: 'Done. Play the review on the canvas or open it in a new tab?' }
        ],
        photos: [
          { msg: 'user', text: 'Build a timeline of this month’s photos from my cloud and show duplicates' },
          { msg: 'agent', text: 'Collected 148 photos, found 12 duplicates. Tick the extras — I will delete only after confirmation.' },
          { canvas: 'photos' },
          { msg: 'agent', text: '3 files selected. Check the card: deletion in the cloud is irreversible.' },
          { canvas: 'confirmDelete' }
        ],
        pay: [
          { msg: 'user', text: 'Pay the invoice I was sent (invoice.pdf)' },
          { msg: 'agent', text: 'Opening the bank and filling in the details. Type the password and the SMS code yourself — I am not looking at the screen at that moment.' },
          { canvas: 'pay' },
          { msg: 'agent', text: 'Stopped at the confirmation. The rest is yours.' },
          { canvas: 'confirmPay' }
        ]
      },
      canvas: {
        videoTitle: 'youtube.com · search results',
        videoBody: '▶ Mac mini review · 12:41',
        photosTitle: 'Timeline · December',
        photosSub: '148 photos from the cloud · 12 duplicates · 3 selected',
        payTitle: 'Payment order',
        payRows: [['Payee', 'Romashka LLC'], ['Amount', '4,800 ₽'], ['Purpose', 'Invoice No. 41'], ['Account', '40702 •••• 7731']],
        confirmPayTitle: 'Confirm the payment',
        confirmPayBody: 'To: Romashka LLC · Amount: 4,800 ₽ · What: invoice No. 41',
        confirmDeleteTitle: 'Delete 3 files in the cloud?',
        confirmDeleteBody: 'What: 3 duplicates · Where: your cloud · Irreversible',
        confirmYes: 'Confirm',
        confirmNo: 'Cancel'
      },
      palette: [
        ['Idea', '#idea'], ['What is inside', '#inside'], ['Boot', '#boot'], ['Disk architecture', '#disk'],
        ['Security', '#security'], ['Proven on hardware', '#evidence'], ['Comparison', '#compare'],
        ['Requirements', '#requirements'], ['FAQ', '#faq'], ['Get started', '#get'],
        ['GitHub · abbakym-design/anos', 'https://github.com/abbakym-design/anos'],
        ['Release v0.1.0-alpha.3', 'https://github.com/abbakym-design/anos/releases/tag/v0.1.0-alpha.3'],
        ['docs/BUILD.md', 'https://github.com/abbakym-design/anos/blob/main/docs/BUILD.md'],
        ['docs/INSTALL.md', 'https://github.com/abbakym-design/anos/blob/main/docs/INSTALL.md'],
        ['docs/ARCHITECTURE.md', 'https://github.com/abbakym-design/anos/blob/main/docs/ARCHITECTURE.md'],
        ['GitHub Issues', 'https://github.com/abbakym-design/anos/issues']
      ]
    }
  }[LANG];

  const wait = (ms) => new Promise((res) => setTimeout(res, ms * SPEED));
  const esc = (s) => s.replace(/[&<>"]/g, (c) => ({ '&': '&amp;', '<': '&lt;', '>': '&gt;', '"': '&quot;' }[c]));

  /* ---------- терминал загрузки ---------- */
  const bootLog = $('#boot-log');
  const bootPin = $('#boot-pin');
  const pinDots = $('#boot-pin-dots');
  let bootRun = 0;

  async function playBoot() {
    if (!bootLog) return;
    const id = ++bootRun;
    bootLog.innerHTML = '';
    bootPin.hidden = true;
    pinDots.innerHTML = '';
    for (let i = 0; i < 6; i++) pinDots.appendChild(document.createElement('i'));

    const lines = DICT.boot;
    for (let i = 0; i < lines.length; i++) {
      const isPinStep = i === 8;
      if (isPinStep) {
        bootPin.hidden = false;
        await wait(260);
        if (id !== bootRun) return;
        const dots = $$('i', pinDots);
        for (const d of dots) {
          d.classList.add('on');
          await wait(90);
          if (id !== bootRun) return;
        }
      }
      const el = document.createElement('div');
      el.className = 'l ' + (lines[i][1] || '');
      el.innerHTML = lines[i][0];
      bootLog.appendChild(el);
      await wait(i < 8 ? 190 : 260);
      if (id !== bootRun) return;
    }
  }
  $('[data-term-replay]')?.addEventListener('click', playBoot);

  /* ---------- демонстрация AI Shell ---------- */
  const chatLog = $('#chat-log');
  const canvas = $('#canvas');
  const shell = $('[data-shell]');
  let shellRun = 0;

  const CANVAS = {
    video: () => `
      <div class="cv-title">${esc(DICT.canvas.videoTitle)}</div>
      <div class="cv-sub">${esc(DICT.canvas.videoBody)}</div>
      <div class="cv-video">
        <div class="cv-video__bar"><span>◀</span><span>▶</span><span>⟳</span><span>youtube.com/watch?v=…</span></div>
        <div class="cv-video__body">${esc(DICT.canvas.videoBody)}</div>
      </div>`,
    photos: () => `
      <div class="cv-title">${esc(DICT.canvas.photosTitle)}</div>
      <div class="cv-sub">${esc(DICT.canvas.photosSub)}</div>
      <div class="cv-grid">${Array.from({ length: 8 }, (_, i) => `<div class="ph${i === 2 || i === 5 || i === 6 ? ' on' : ''}" style="animation-delay:${i * 45}ms"></div>`).join('')}</div>`,
    pay: () => `
      <div class="cv-title">${esc(DICT.canvas.payTitle)}</div>
      <div class="cv-sub">&nbsp;</div>
      <div class="cv-pay">${DICT.canvas.payRows.map(([k, v]) => `<div class="cv-pay__row"><span>${esc(k)}</span><span>${esc(v)}</span></div>`).join('')}</div>`,
    confirmPay: () => confirmCard(DICT.canvas.confirmPayTitle, DICT.canvas.confirmPayBody),
    confirmDelete: () => confirmCard(DICT.canvas.confirmDeleteTitle, DICT.canvas.confirmDeleteBody)
  };

  function confirmCard(title, body) {
    const wrap = document.createElement('div');
    wrap.className = 'cv-confirm';
    wrap.innerHTML = `<div class="cv-confirm__t">${esc(title)}</div><div class="cv-confirm__b">${esc(body)}</div>
      <div class="cv-confirm__actions"><button class="cv-btn" type="button" data-confirm>${esc(DICT.canvas.confirmYes)}</button>
      <button class="cv-btn cv-btn--ghost" type="button" data-cancel>${esc(DICT.canvas.confirmNo)}</button></div>`;
    return wrap;
  }

  function addMsg(kind, text) {
    const el = document.createElement('div');
    el.className = 'msg msg--' + kind;
    el.textContent = text;
    chatLog.appendChild(el);
    chatLog.scrollTop = chatLog.scrollHeight;
  }

  function pushCanvas(node) {
    let content = node;
    if (typeof node === 'string') {
      const tpl = document.createElement('template');
      tpl.innerHTML = node.trim();
      content = tpl.content;
    }
    if (canvas.firstChild) canvas.appendChild(content);
    else canvas.replaceChildren(content);
  }

  async function playScenario(name) {
    if (!chatLog || !canvas) return;
    const id = ++shellRun;
    chatLog.innerHTML = '';
    canvas.innerHTML = '';
    $$('.shell__tab', shell).forEach((t) => t.setAttribute('aria-selected', String(t.dataset.scenario === name)));

    for (const step of DICT.scenarios[name]) {
      if (step.msg) {
        addMsg(step.msg, step.text);
        await wait(700);
      } else if (step.canvas) {
        const node = CANVAS[step.canvas]();
        pushCanvas(node);
        await wait(900);
      }
      if (id !== shellRun) return;
    }
  }

  shell?.addEventListener('click', (e) => {
    const tab = e.target.closest('.shell__tab');
    if (tab) { playScenario(tab.dataset.scenario); return; }

    if (e.target.closest('[data-shell-stop]')) {
      shellRun++;
      addMsg('stop', DICT.stopped);
      return;
    }

    const yes = e.target.closest('[data-confirm]');
    const no = e.target.closest('[data-cancel]');
    if (yes || no) {
      const card = e.target.closest('.cv-confirm');
      card?.querySelector('.cv-confirm__actions')?.remove();
      if (yes) { addMsg('user', DICT.canvas.confirmYes); addMsg('agent', DICT.confirmed); addMsg('agent', DICT.done); }
      else { addMsg('user', DICT.canvas.confirmNo); addMsg('agent', DICT.stopped); }
    }
  });

  /* ---------- подсветка карточек за курсором ---------- */
  $$('[data-spotlight]').forEach((box) => {
    let raf = 0;
    box.addEventListener('pointermove', (e) => {
      if (raf) return;
      raf = requestAnimationFrame(() => {
        raf = 0;
        for (const card of $$('.card', box)) {
          const r = card.getBoundingClientRect();
          card.style.setProperty('--mx', (e.clientX - r.left) + 'px');
          card.style.setProperty('--my', (e.clientY - r.top) + 'px');
        }
      });
    });
  });

  /* ---------- появление блоков при скролле ---------- */
  const revealTargets = $$('.sec-head, .postulates .card, .contrast .card, .bento .card, .chain__viz, .fails .card, .disk .card, .guards .card, .warn, .stats .card, .gallery .shot, .req .card, .faq__i, .get__code, .get__links .card');
  if (reduced || !('IntersectionObserver' in window)) {
    revealTargets.forEach((el) => el.classList.add('is-in'));
  } else {
    const io = new IntersectionObserver((entries) => {
      for (const en of entries) {
        if (!en.isIntersecting) continue;
        en.target.classList.add('is-in');
        io.unobserve(en.target);
      }
    }, { rootMargin: '0px 0px -8% 0px', threshold: 0.08 });
    revealTargets.forEach((el) => { el.setAttribute('data-reveal', ''); io.observe(el); });
  }

  /* ---------- цепочка загрузки: шаг ↔ узел ---------- */
  const chain = $('[data-chain]');
  if (chain) {
    const steps = $$('.chain__step', chain);
    const nodes = $$('.chain__node', chain);
    const viz = $('.chain__viz', chain);
    const setActive = (i) => {
      steps.forEach((s, k) => s.classList.toggle('is-active', k === i));
      nodes.forEach((n, k) => n.classList.toggle('is-active', k <= i));
      viz?.style.setProperty('--p', String(i / Math.max(1, steps.length - 1)));
    };
    setActive(0);
    if ('IntersectionObserver' in window) {
      const io2 = new IntersectionObserver((entries) => {
        for (const en of entries) if (en.isIntersecting) setActive(steps.indexOf(en.target));
      }, { rootMargin: '-45% 0px -45% 0px' });
      steps.forEach((s) => io2.observe(s));
    }
  }

  /* ---------- копирование команд ---------- */
  $$('[data-copy]').forEach((btn) => {
    const original = btn.textContent;
    btn.addEventListener('click', async () => {
      const text = btn.getAttribute('data-copy') || '';
      let ok = false;
      try { await navigator.clipboard.writeText(text); ok = true; } catch {
        const ta = document.createElement('textarea');
        ta.value = text;
        ta.style.cssText = 'position:fixed;opacity:0';
        document.body.appendChild(ta);
        ta.select();
        try { ok = document.execCommand('copy'); } catch { ok = false; }
        ta.remove();
      }
      btn.textContent = ok ? DICT.copied : DICT.copyFailed;
      btn.classList.toggle('is-done', ok);
      setTimeout(() => { btn.textContent = original; btn.classList.remove('is-done'); }, 1600);
    });
  });

  /* ---------- командная палитра (⌘K / Ctrl+K) ---------- */
  const palette = $('#palette');
  const pInput = $('#palette-input');
  const pList = $('#palette-list');
  const SECTION_TAG = LANG === 'en' ? 'section' : 'раздел';

  if (palette && pInput && pList) {
    let current = [];
    let sel = 0;

    const render = (q = '') => {
      const query = q.trim().toLowerCase();
      current = DICT.palette
        .map(([label, href]) => ({ label, href }))
        .filter((it) => !query || it.label.toLowerCase().includes(query) || it.href.toLowerCase().includes(query));
      sel = 0;
      pList.replaceChildren(...current.map((it, i) => {
        const li = document.createElement('li');
        li.setAttribute('role', 'option');
        li.setAttribute('aria-selected', String(i === 0));
        const a = document.createElement('a');
        a.href = it.href;
        a.textContent = it.label;
        if (!it.href.startsWith('#')) { a.target = '_blank'; a.rel = 'noopener'; }
        const small = document.createElement('small');
        small.textContent = it.href.startsWith('#') ? SECTION_TAG : '↗';
        a.appendChild(small);
        li.appendChild(a);
        return li;
      }));
    };

    const mark = (next) => {
      if (!current.length) return;
      sel = (next + current.length) % current.length;
      $$('li', pList).forEach((li, i) => li.setAttribute('aria-selected', String(i === sel)));
      $$('li', pList)[sel]?.scrollIntoView({ block: 'nearest' });
    };

    const open = () => {
      if (palette.open) return;
      pInput.value = '';
      render('');
      palette.showModal();
      pInput.focus();
    };

    $$('[data-open-palette]').forEach((b) => b.addEventListener('click', open));

    document.addEventListener('keydown', (e) => {
      if ((e.metaKey || e.ctrlKey) && e.key.toLowerCase() === 'k') { e.preventDefault(); palette.open ? palette.close() : open(); }
    });

    pInput.addEventListener('input', () => render(pInput.value));
    pInput.addEventListener('keydown', (e) => {
      if (e.key === 'ArrowDown') { e.preventDefault(); mark(sel + 1); }
      else if (e.key === 'ArrowUp') { e.preventDefault(); mark(sel - 1); }
      else if (e.key === 'Enter') { e.preventDefault(); $$('li a', pList)[sel]?.click(); }
    });

    pList.addEventListener('click', (e) => { if (e.target.closest('a')) palette.close(); });
    palette.addEventListener('click', (e) => { if (e.target === palette) palette.close(); });
    palette.addEventListener('close', () => { pInput.value = ''; });
  }

  /* ---------- старт ---------- */
  playBoot();
  playScenario('video');
})();
