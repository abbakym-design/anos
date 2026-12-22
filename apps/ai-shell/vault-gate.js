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
  submit.textContent = enrolling ? 'Create Vault' : 'Open Vault';
  status.textContent = result.error || (enrolling
    ? 'Create a PIN with 10 to 32 digits. Use a random sequence.'
    : 'Enter your PIN to open AI Shell.');
  if (result.retry) status.textContent = 'Try again in ' + result.retry + ' s.';
  if (state) pin.focus();
}

async function request(payload) {
  if (busy) return;
  setBusy(true);
  status.textContent = 'Please wait…';
  try {
    render(await window.vault.request(payload));
  } catch {
    render({ error: 'The vault service is not responding.' });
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
    status.textContent = 'The PINs do not match.';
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
