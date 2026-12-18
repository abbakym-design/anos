#!/usr/bin/env node
// Минимальный CDP-клиент для управления оболочкой ANOS на устройстве.
// Использование: node lab/acer-cdp.mjs <команда> [аргументы]
//   state                     — состояние чата/холста
//   send "<текст>"            — отправить задачу в чат
//   eval "<js>"               — выполнить JS в renderer
//   wait <секунд>             — ждать и печатать состояние
import { readFileSync } from 'node:fs';

const CDP = 'http://127.0.0.1:9222';

async function targets() {
  const response = await fetch(`${CDP}/json/list`);
  return response.json();
}

async function shellTarget() {
  const list = await targets();
  const page = list.find(t => t.url.includes('/apps/ai-shell/index.html'));
  if (!page) throw new Error('страница оболочки не найдена');
  return page;
}

class Session {
  constructor(url) {
    this.url = url;
    this.id = 0;
    this.pending = new Map();
  }
  async open() {
    this.socket = new WebSocket(this.url);
    this.socket.addEventListener('message', event => {
      const message = JSON.parse(event.data);
      const resolve = this.pending.get(message.id);
      if (resolve) {
        this.pending.delete(message.id);
        resolve(message);
      }
    });
    await new Promise((resolve, reject) => {
      this.socket.addEventListener('open', resolve, { once: true });
      this.socket.addEventListener('error', reject, { once: true });
    });
  }
  send(method, params = {}) {
    const id = ++this.id;
    return new Promise(resolve => {
      this.pending.set(id, resolve);
      this.socket.send(JSON.stringify({ id, method, params }));
    });
  }
  async evaluate(expression) {
    const reply = await this.send('Runtime.evaluate', {
      expression,
      awaitPromise: true,
      returnByValue: true,
    });
    if (reply.result?.exceptionDetails) {
      throw new Error(JSON.stringify(reply.result.exceptionDetails).slice(0, 400));
    }
    return reply.result?.result?.value;
  }
  close() { this.socket.close(); }
}

const STATE_JS = `(() => {
  const text = selector => document.querySelector(selector)?.textContent?.trim() ?? null;
  const visible = selector => {
    const node = document.querySelector(selector);
    return Boolean(node && !node.hidden);
  };
  const prompt = document.querySelector('#prompt');
  return {
    promptValue: prompt ? prompt.value : null,
    promptDisabled: prompt ? prompt.disabled : null,
    stopDisabled: document.querySelector('#stop')?.disabled ?? null,
    status: text('#status-line') ?? text('[role=status]'),
    chat: text('#chat-log') ?? text('#messages') ?? null,
    canvasTitle: text('#canvas-title'),
    canvasType: text('#canvas-type'),
    canvasVisible: visible('#canvas-panel'),
    canvasText: document.querySelector('#canvas-content')?.innerText?.slice(0, 600) ?? null,
    tabs: [...document.querySelectorAll('#web-tabs button, #web-tabs a')].map(n => n.textContent.trim()).slice(0, 8),
    body: document.body.innerText.slice(0, 1200),
  };
})()`;

const [command, ...args] = process.argv.slice(2);

const page = await shellTarget();
const session = new Session(page.webSocketDebuggerUrl);
await session.open();
try {
  if (command === 'state') {
    console.log(JSON.stringify(await session.evaluate(STATE_JS), null, 2));
  } else if (command === 'eval') {
    console.log(JSON.stringify(await session.evaluate(args.join(' ')), null, 2));
  } else if (command === 'send') {
    const text = args.join(' ');
    await session.evaluate(`(() => {
      const prompt = document.querySelector('#prompt');
      prompt.focus();
      prompt.value = ${JSON.stringify(text)};
      prompt.dispatchEvent(new Event('input', { bubbles: true }));
      const form = prompt.closest('form');
      form.requestSubmit();
      return true;
    })()`);
    console.log('отправлено:', text);
  } else if (command === 'wait') {
    const seconds = Number(args[0] || 10);
    for (let i = 0; i < seconds; i += 5) {
      await new Promise(r => setTimeout(r, 5000));
      const state = await session.evaluate(STATE_JS);
      console.log(JSON.stringify({ t: i + 5, status: state.status, stopDisabled: state.stopDisabled, canvasTitle: state.canvasTitle, tabs: state.tabs }));
    }
    console.log(JSON.stringify(await session.evaluate(STATE_JS), null, 2));
  } else {
    console.log('команды: state | send "<текст>" | eval "<js>" | wait <секунд>');
  }
} finally {
  session.close();
}
