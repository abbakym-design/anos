'use strict';

const assert = require('node:assert/strict');
const { readFileSync } = require('node:fs');
const { join } = require('node:path');
const { test } = require('node:test');

const directory = join(__dirname, '../../apps/ai-shell/locales');
const read = name => JSON.parse(readFileSync(join(directory, name + '.json'), 'utf8'));

test('English is the default locale and Russian is selectable', () => {
  const en = read('en');
  const ru = read('ru');
  assert.equal(en.name, 'English');
  assert.equal(ru.name, 'Русский');
  assert.equal(en.strings['Настройка языка'], undefined);
  assert.equal(en.strings['Проверка обновлений не удалась.'], 'Update check failed.');
  assert.equal(en.strings['Видео H.264 · аппаратное ускорение работает'], 'H.264 video · hardware acceleration is working');
  assert.equal(ru.strings['Session Vault'], 'Сейф сессий');
  assert.equal(ru.strings['Enter your PIN to open AI Shell.'], 'Введите PIN, чтобы открыть AI Shell.');
});

test('the renderer loads locales and the gate asks the vault for the chosen language', () => {
  const renderer = readFileSync(join(__dirname, '../../apps/ai-shell/renderer.js'), 'utf8');
  const gate = readFileSync(join(__dirname, '../../apps/ai-shell/vault-gate.js'), 'utf8');
  assert.match(renderer, /window\.shell\.i18n\(\)/);
  assert.match(renderer, /translateDom\(document\)/);
  assert.match(renderer, /closest\('#transcript'\)/);
  assert.match(gate, /window\.vault\.locale\(\)/);
});

test('owner v94 customisations merged after v96 have English labels', () => {
  const en = read('en');
  assert.equal(en.strings['На весь экран'], 'Full screen');
  assert.equal(en.strings['Готово'], 'Done');
  assert.equal(en.strings[' · платно'], ' · paid');
  const renderer = readFileSync(join(__dirname, '../../apps/ai-shell/renderer.js'), 'utf8');
  const provider = readFileSync(join(__dirname, '../../apps/ai-shell/provider.cjs'), 'utf8');
  assert.match(renderer, /translateUiText\(fullscreen \? 'Свернуть'/);
  assert.match(provider, /opencode\/deepseek-v4\.1-flash-fast/);
});
