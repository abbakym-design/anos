'use strict';

const origin = 'https://www.youtube.com';
const idPattern = /^[A-Za-z0-9_-]{11}$/u;
const clean = value => String(value || '').replace(/[\p{Cc}\p{Cf}]/gu, ' ').replace(/\s+/gu, ' ').trim();

function youtubeCommand(input) {
  // Голосовой ввод (Whisper) добавляет конечную пунктуацию: «Пауза.».
  const text = String(input || '').trim().replace(/[.!?…]+$/u, '').replace(/\s+/gu, ' ');
  const match = /^(?:открой(?:те)?\s+)?(?:youtube|ютуб)(?:\s*[,.:]?\s*(?:и\s+)?(?:найди(?:те)?|поиск)\s+(.+)|\s*[:]\s*(.+))$/iu.exec(text)
    || /^(?:найди(?:те)?|поищи(?:те)?)\s+(?:на|в)\s+(?:youtube|ютубе?)\s+(.+)$/iu.exec(text);
  if (match) return { action: 'search', query: clean(match[1] || match[2]).slice(0, 140) };
  if (/^(?:открой(?:те)?|покажи(?:те)?)\s+(?:youtube|ютуб)[.!]?$/iu.test(text)) return { action: 'home' };
  const play = /^(?:открой(?:те)?|включи(?:те)?)\s+(?:ролик|видео)\s+(?:номер\s+)?([1-8])$/iu.exec(text);
  if (play) return { action: 'open-result', index: Number(play[1]) - 1 };
  if (/^(?:пауза(?:\s+видео)?|поставь\s+видео\s+на\s+паузу)$/iu.test(text)) return { action: 'pause' };
  if (/^(?:продолжи(?:ть)?\s+видео|возобнови\s+видео)$/iu.test(text)) return { action: 'play' };
}

function youtubeURL(action, value) {
  if (action === 'home') return new URL('/', origin);
  if (action === 'search' && typeof value === 'string' && value.trim() && value.length <= 140) {
    const url = new URL('/results', origin);
    url.searchParams.set('search_query', value.trim());
    return url;
  }
  if (action === 'watch' && typeof value === 'string' && idPattern.test(value)) {
    const url = new URL('/watch', origin);
    url.searchParams.set('v', value);
    return url;
  }
  throw new Error('Уточните запрос для YouTube.');
}

function youtubeResults(rows) {
  if (!Array.isArray(rows)) return [];
  const results = new Map();
  for (const row of rows.slice(0, 20)) {
    const title = typeof row?.title === 'string' ? clean(row.title).slice(0, 140) : '';
    if (title && typeof row.id === 'string' && idPattern.test(row.id) && !results.has(row.id)) {
      results.set(row.id, { id: row.id, title });
    }
    if (results.size >= 8) break;
  }
  return [...results.values()];
}

const resultsScript = `Array.from(document.querySelectorAll('ytd-video-renderer a#video-title')).slice(0,20).flatMap(a => {
  const url = new URL(a.href, location.origin);
  return url.origin === location.origin && url.pathname === '/watch' && a.getClientRects().length
    ? [{ id: url.searchParams.get('v'), title: a.textContent }] : [];
})`;

module.exports = { origin, youtubeCommand, youtubeURL, youtubeResults, resultsScript };
