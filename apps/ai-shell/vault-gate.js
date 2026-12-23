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
let state;
let busy = false;
let gateEntries = [];

function tr(value) {
  let out = String(value);
  for (const [source, translated] of gateEntries) {
    if (out.includes(source)) out = out.split(source).join(translated);
  }
  return out;
}

function translateGateDom() {
  if (typeof document.createTreeWalker !== 'function') return;
  const walker = document.createTreeWalker(document.body, NodeFilter.SHOW_TEXT);
  while (walker.nextNode()) {
    const node = walker.currentNode;
    if (!node.parentNode || ['SCRIPT', 'STYLE'].includes(node.parentNode.tagName)) continue;
    const value = node.nodeValue || '';
    const translated = tr(value);
    if (translated !== value) node.nodeValue = translated;
  }
  document.documentElement.lang = window.gateLanguage || 'en';
}

async function loadGateLocale() {
  if (!window.vault || typeof window.vault.locale !== 'function') return;
  try {
    const result = await window.vault.locale();
    if (!result || result.error) return;
    window.gateLanguage = result.language;
    gateEntries = Object.entries(result.strings || {}).sort((a, b) => b[0].length - a[0].length);
    translateGateDom();
  } catch {}
}

function setBusy(value) {
  busy = value;
  for (const control of [submit, reset, retry]) {
    control.disabled = value;
  }
}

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
  submit.textContent = tr(enrolling ? 'Create Vault' : 'Open Vault');
  status.textContent = tr(result.error || (enrolling
    ? 'Create a PIN with 10 to 32 digits. Use a random sequence.'
    : 'Enter your PIN to open AI Shell.'));
  if (result.retry) status.textContent = tr('Try again in ') + result.retry + tr(' s.');
  if (state) pin.focus();
}

async function request(payload) {
  if (busy) return;
  setBusy(true);
  status.textContent = tr('Please wait…');
  try {
    render(await window.vault.request(payload));
  } catch {
    render({ error: tr('The vault service is not responding.') });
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
    status.textContent = tr('The PINs do not match.');
    pin.focus();
    return;
  }
  void request({ action: state === 'new' ? 'enroll' : 'unlock', pin: value });
});
reset.addEventListener('click', () => {
  if (confirm.value !== 'DELETE VAULT') {
    confirm.focus();
    return;
  }
  confirm.value = '';
  void request({ action: 'reset', confirmation: 'DELETE VAULT' });
});
retry.addEventListener('click', () => void request({ action: 'status' }));
void loadGateLocale();
void request({ action: 'status' });

// Keep a read-only status poll so the gate closes by itself if the vault was
// unlocked elsewhere; it never touches the form or the entered PIN.
window.setInterval(async () => {
  if (busy) return;
  try {
    await window.vault.request({ action: 'status' });
  } catch {
    // The vault service is unavailable — the screen stays and can be retried.
  }
}, 1500);
