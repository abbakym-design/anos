'use strict';

const actionNode = id => document.getElementById(id);
const approvalDialog = actionNode('action-dialog');
const journalDialog = actionNode('journal-dialog');
const codeForm = actionNode('bank-code-form');
const codeInput = actionNode('bank-code');
const approveButton = actionNode('action-approve');
let displayedAction;

function renderJournal(items) {
  const view = actionNode('journal-entries');
  view.replaceChildren(...[...items].reverse().map(entry => {
    const row = document.createElement('li');
    const time = document.createElement('time');
    time.dateTime = entry.at;
    time.textContent = new Date(entry.at).toLocaleTimeString('ru');
    row.append(time, ' · ' + entry.actor + ' · ' + entry.action + ' · ' + entry.result);
    return row;
  }));
}

async function openJournal() {
  renderJournal(await window.shell.actionJournal());
  if (!journalDialog.open) journalDialog.showModal();
}

async function resolveAction(run) {
  try {
    const result = await run();
    if (result?.error) {
      actionNode('action-error').textContent = result.error;
      actionNode('journal-status').textContent = result.error;
    }
    if (result?.status) {
      actionNode('journal-status').textContent = result.status;
      await openJournal();
    }
  } catch {
    actionNode('action-error').textContent = 'Не удалось обработать подтверждение.';
  }
}

window.shell.onConfirmation(card => {
  displayedAction = card;
  codeInput.value = '';
  actionNode('action-error').textContent = '';
  if (!card) {
    if (approvalDialog.open) approvalDialog.close();
    return;
  }
  actionNode('action-title').textContent = card.title;
  actionNode('action-notice').textContent = card.notice || '';
  actionNode('action-details').replaceChildren(...card.rows.flatMap(([label, value]) => {
    const left = document.createElement('dt');
    const right = document.createElement('dd');
    left.textContent = label;
    right.textContent = value;
    return [left, right];
  }));
  codeForm.hidden = card.phase !== 'bank';
  approveButton.hidden = card.phase === 'bank';
  if (!approvalDialog.open) approvalDialog.showModal();
  if (card.phase === 'bank') codeInput.focus();
  else actionNode('action-reject').focus();
});

approveButton.addEventListener('click', () => {
  if (displayedAction) resolveAction(() => window.shell.approveAction(displayedAction.token));
});
codeForm.addEventListener('submit', event => {
  event.preventDefault();
  const code = codeInput.value;
  codeInput.value = '';
  if (displayedAction) resolveAction(() => window.shell.submitBankCode(displayedAction.token, code));
});
function rejectAction() {
  if (displayedAction) window.shell.rejectAction(displayedAction.token);
}
actionNode('action-reject').addEventListener('click', rejectAction);
approvalDialog.addEventListener('cancel', event => {
  event.preventDefault();
  rejectAction();
});

window.shell.onJournal(renderJournal);
actionNode('journal-open').addEventListener('click', openJournal);
actionNode('journal-close').addEventListener('click', () => journalDialog.close());
actionNode('demo-invoice').addEventListener('click', () => resolveAction(() => window.shell.demoInvoice('office')));
