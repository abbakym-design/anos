'use strict';

// Only assistant text is a reply. CLI progress and tool output are not replies.
function createOpenCodeOutput(onText = () => {}) {
  let pending = '', text = '', error = '', malformed = false;
  const tools = { total: 0, failed: 0 };
  const usage = { steps: 0, costReported: false, costSteps: 0, tokenSteps: 0,
    costUSD: 0, input: 0, output: 0, reasoning: 0, cacheRead: 0, cacheWrite: 0 };
  const steps = new Set();
  const nonnegative = value => typeof value === 'number' && Number.isFinite(value) && value >= 0;
  function line(value) {
    if (!value.trim()) return;
    let event;
    try { event = JSON.parse(value); } catch { malformed = true; return; }
    if (event.type === 'text' && typeof event.part?.text === 'string') {
      text = (text + event.part.text).slice(-16000);
      onText(text);
    }
    if (event.type === 'error') error = String(event.error?.message || 'OpenCode сообщил об ошибке.');
    if (event.type === 'step_finish' && event.part?.id && !steps.has(event.part.id)) {
      steps.add(event.part.id);
      usage.steps++;
      if (nonnegative(event.part.cost)) {
        usage.costUSD += event.part.cost;
        usage.costSteps++;
        usage.costReported = true;
      }
      const tokens = event.part.tokens || {};
      if (nonnegative(tokens.input) && nonnegative(tokens.output)) usage.tokenSteps++;
      for (const name of ['input', 'output', 'reasoning']) if (nonnegative(tokens[name])) usage[name] += tokens[name];
      if (nonnegative(tokens.cache?.read)) usage.cacheRead += tokens.cache.read;
      if (nonnegative(tokens.cache?.write)) usage.cacheWrite += tokens.cache.write;
    }
    if (event.type === 'tool_use') {
      const status = event.part?.state?.status;
      if (status === 'error') { tools.failed++; tools.total++; }
      else if (status === 'completed') tools.total++;
    }
  }
  return {
    push(chunk) {
      pending += chunk;
      let end;
      while ((end = pending.indexOf('\n')) >= 0) {
        line(pending.slice(0, end)); pending = pending.slice(end + 1);
      }
      if (pending.length > 1024 * 1024) { pending = ''; malformed = true; }
    },
    finish() {
      line(pending); pending = '';
      return { text: text.trim(), error, malformed, tools, usage };
    },
  };
}

module.exports = { createOpenCodeOutput };
