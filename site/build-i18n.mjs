#!/usr/bin/env node
/* Сборка английской версии: site/index.html (RU) + i18n/en.json → site/en/index.html.
   Запуск:  node build-i18n.mjs
   Заменяет текст элементов с data-i18n="key" и атрибуты data-i18n-<attr>="key",
   переписывает относительные пути на "../" и ставит lang="en". */

import { readFile, writeFile, mkdir } from 'node:fs/promises';
import { fileURLToPath } from 'node:url';
import { dirname, join } from 'node:path';

const root = dirname(fileURLToPath(import.meta.url));
const src = join(root, 'index.html');
const dictPath = join(root, 'i18n', 'en.json');
const outDir = join(root, 'en');
const out = join(outDir, 'index.html');

const [html, dictRaw] = await Promise.all([readFile(src, 'utf8'), readFile(dictPath, 'utf8')]);
const dict = JSON.parse(dictRaw);
const used = new Set();
const missing = new Set();

const escAttr = (v) => v.replace(/&/g, '&amp;').replace(/"/g, '&quot;');
const escText = (v) => v.replace(/&/g, '&amp;').replace(/</g, '&lt;').replace(/>/g, '&gt;');

/* 1. текст элементов (все элементы с data-i18n содержат только текст) */
let out1 = html.replace(/<(\w+)([^>]*?)data-i18n="([^"]+)"([^>]*)>([\s\S]*?)<\/\1>/g, (m, tag, a1, key, a2, inner) => {
  const val = dict[key];
  if (val === undefined) { missing.add(key); return m; }
  used.add(key);
  return `<${tag}${a1}${a2}>${escText(val)}</${tag}>`;
});

/* 2. атрибуты: data-i18n-content / -placeholder / -aria-label / -alt */
const ATTRS = ['content', 'placeholder', 'aria-label', 'alt'];
out1 = out1.replace(/<[^>]*data-i18n-([a-z-]+)="([^"]+)"[^>]*>/g, (tag, attr, key) => {
  if (!ATTRS.includes(attr)) return tag;
  const val = dict[key];
  if (val === undefined) { missing.add(key); return tag; }
  used.add(key);
  const re = new RegExp(`(\\s${attr}=")[^"]*(")`);
  if (!re.test(tag)) { missing.add(key + ' (нет атрибута ' + attr + ')'); return tag; }
  return tag.replace(re, `$1${escAttr(val)}$2`).replace(/\sdata-i18n-[a-z-]+="[^"]*"/, '');
});

/* 3. язык, канонические ссылки и относительные пути */
let en = out1
  .replace('<html lang="ru">', '<html lang="en">')
  .replace('<link rel="canonical" href="https://getanos.io/">', '<link rel="canonical" href="https://getanos.io/en/">')
  .replace('<link rel="alternate" hreflang="ru" href="https://getanos.io/">', '<link rel="alternate" hreflang="ru" href="https://getanos.io/">')
  .replace('<meta property="og:url" content="https://getanos.io/">', '<meta property="og:url" content="https://getanos.io/en/">')
  .replaceAll('href="assets/', 'href="../assets/')
  .replaceAll('src="assets/', 'src="../assets/')
  .replaceAll('href="styles.css"', 'href="../styles.css"')
  .replaceAll('src="app.js"', 'src="../app.js"')
  .replaceAll('href="en/"', 'href="../"');

/* 4. проверки */
const leftover = en.match(/data-i18n[^=]*="[^"]*"/g);
const unused = Object.keys(dict).filter((k) => !used.has(k));

await mkdir(outDir, { recursive: true });
await writeFile(out, en, 'utf8');

console.log(`en/index.html: ${(en.length / 1024).toFixed(1)} КБ, ключей применено: ${used.size}`);
if (missing.size) console.warn('НЕТ перевода:', [...missing].join(', '));
if (leftover) console.warn('Остались data-i18n:', leftover.join(', '));
if (unused.length) console.warn('Неиспользованные ключи:', unused.join(', '));
if (missing.size || leftover) process.exitCode = 1;
