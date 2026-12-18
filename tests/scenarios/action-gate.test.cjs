'use strict';

const test = require('node:test');
const assert = require('node:assert/strict');
const { createActionGate } = require('../../apps/ai-shell/action-gate.cjs');

function setup() {
  let card;
  let clock = 0;
  let executed = 0;
  let payload = { target: 'fixture', amount: 125000 };
  const events = [];
  const gate = createActionGate({ changed: value => { card = value; }, journal: e => events.push(e), now: () => clock, ttl: 5000 });
  return {
    gate, events,
    issue(bank) {
      gate.issue({ payload, card: { title: 'Учебное действие' }, bank, readCurrent: () => payload,
        execute: () => { executed++; return { status: 'Готово' }; } });
      return card.token;
    },
    change: () => { payload.amount++; },
    expire: () => { clock += 5100; },
    get token() { return card?.token; },
    get executed() { return executed; },
  };
}

test('changing the amount or expiring the card blocks the original token', async () => {
  const state = setup();
  const old = state.issue(false);
  state.change();
  assert.ok((await state.gate.confirm(old)).error);
  const stale = state.issue(false);
  state.expire();
  assert.ok((await state.gate.confirm(stale)).error);
  assert.equal(state.executed, 0);
});

test('one simultaneous confirmation executes the operation', async () => {
  const state = setup();
  const token = state.issue(false);
  const results = await Promise.all([state.gate.confirm(token), state.gate.confirm(token)]);
  assert.equal(state.executed, 1);
  assert.equal(results.filter(result => result.error).length, 1);
});

test('the training bank issues a separate challenge and secrets stay out of the journal', async () => {
  const state = setup();
  const token = state.issue(true);
  await state.gate.confirm(token);
  const challenge = state.token;
  assert.notEqual(challenge, token);
  assert.equal(state.executed, 0);
  assert.ok((await state.gate.bankCode(token, '246810')).error);
  assert.ok((await state.gate.bankCode(challenge, '111111')).error);
  await state.gate.bankCode(challenge, '246810');
  assert.equal(state.executed, 1);
  assert.ok((await state.gate.bankCode(challenge, '246810')).error);
  assert.equal(JSON.stringify(state.events).includes('246810'), false);
  assert.equal(JSON.stringify(state.events).includes(challenge), false);
});
