'use strict';

const { createHash, randomBytes } = require('node:crypto');

const same = (left, right) => digest(left) === digest(right);
function digest(value) {
  return createHash('sha256').update(JSON.stringify(value)).digest('hex');
}
function nonce() {
  return randomBytes(24).toString('base64url');
}

const invoices = {
  office: { reference: 'ANOS-DEMO-001', recipient: 'Учебный поставщик «Орбита»', amountMinor: 125000, currency: 'RUB' },
  supplies: { reference: 'ANOS-DEMO-002', recipient: 'Учебный поставщик «Вега»', amountMinor: 249000, currency: 'RUB' },
};

function createActionGate({ changed, journal, now = Date.now, ttl = 90_000 }) {
  let active;
  let timer;

  function send() {
    changed(active ? { ...active.card, phase: active.phase, token: active.token } : null);
  }

  function log(record, result) {
    journal({ action: record.card.title, actor: 'Пользователь', result, at: new Date(now()).toISOString() });
  }

  function close(result) {
    if (!active) return;
    if (result) log(active, result);
    clearTimeout(timer);
    active = undefined;
    send();
  }

  function schedule() {
    clearTimeout(timer);
    timer = setTimeout(() => close('Время подтверждения истекло'), ttl).unref();
  }

  function issue({ payload, card, readCurrent, execute, bank = false }) {
    close('Заменено новой операцией');
    active = {
      token: nonce(), phase: 'confirm', deadline: now() + ttl, payload: structuredClone(payload),
      card: structuredClone(card), readCurrent, execute, bank, bankAttempts: 0,
    };
    log(active, 'Запрошено подтверждение');
    schedule();
    send();
  }

  function verify(token, phase) {
    if (!active || active.token !== token || active.phase !== phase) return false;
    if (now() >= active.deadline || !same(active.payload, active.readCurrent())) {
      close('Параметры изменились или время истекло');
      return false;
    }
    return true;
  }

  async function commit() {
    const record = active;
    close();
    log(record, 'Подтверждение использовано');
    try {
      const result = await record.execute(record.payload);
      log(record, result?.error ? 'Операция завершилась ошибкой' : 'Выполнено');
      return result;
    } catch {
      log(record, 'Операция завершилась ошибкой');
      return { error: 'Действие не завершилось.' };
    }
  }

  async function confirm(token) {
    if (!verify(token, 'confirm')) return { error: 'Подтверждение недействительно.' };
    if (!active.bank) return commit();
    log(active, 'Реквизиты подтверждены');
    active.phase = 'bank';
    active.token = nonce();
    active.deadline = now() + ttl;
    schedule();
    send();
  }

  async function bankCode(token, code) {
    if (!verify(token, 'bank')) return { error: 'Код относится к закрытой операции.' };
    if (code !== '246810') {
      active.bankAttempts++;
      log(active, 'Учебный банк отклонил код');
      if (active.bankAttempts >= 3) close('Операция отменена');
      return { error: 'Учебный банк отклонил код.' };
    }
    return commit();
  }

  return {
    issue, confirm, bankCode,
    cancel: () => close('Отменено'),
    reject(token) {
      if (active?.token === token) close('Отклонено');
    },
  };
}

module.exports = { createActionGate, invoices };
