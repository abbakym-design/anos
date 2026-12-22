'use strict';

const assert = require('node:assert/strict');
const { readFileSync } = require('node:fs');
const { join } = require('node:path');
const { test } = require('node:test');

const directory = join(__dirname, '../../apps/ai-shell');
const html = readFileSync(join(directory, 'vault-gate.html'), 'utf8');
const script = readFileSync(join(directory, 'vault-gate.js'), 'utf8');

test('PIN gate is English and offers only PIN entry and vault reset', () => {
  assert.match(html, /<html lang="en">/);
  assert.match(html, /<h1>Session Vault<\/h1>/);
  assert.match(html, /Forgot PIN\?/);
  assert.match(html, /DELETE VAULT/);
  assert.doesNotMatch(html, /\p{Script=Cyrillic}/u);
  assert.doesNotMatch(script, /\p{Script=Cyrillic}/u);
  assert.doesNotMatch(html, /wifi-scan|boot-log|network-summary/);
  assert.match(script, /window\.vault\.request\(\{ action: 'unlock', pin: value \}\)/);
  assert.match(script, /action: 'reset', confirmation: 'DELETE VAULT'/);
});
