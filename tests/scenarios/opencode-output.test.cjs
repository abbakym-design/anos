const assert = require('node:assert/strict');
const { test } = require('node:test');
const { createOpenCodeOutput } = require('../../apps/ai-shell/opencode-output.cjs');

test('only assistant text becomes a reply, tool output is counted without copying its contents', () => {
  const parser = createOpenCodeOutput();
  const wire = [
    { type: 'step_start' },
    { type: 'tool_use', part: { tool: 'youtube_search', state: { status: 'completed', output: 'search results' } } },
    { type: 'tool_use', part: { tool: 'anos_browser_select', state: { status: 'error', error: 'private error data' } } },
    { type: 'text', part: { text: 'Finished.' } },
  ].map(event => JSON.stringify(event)).join('\n');
  for (let i = 0; i < wire.length; i += 7) parser.push(wire.slice(i, i + 7));
  const { usage, ...result } = parser.finish();
  assert.equal(usage.costReported, false);
  assert.deepEqual(result, {
    text: 'Finished.', error: '', malformed: false,
    tools: { total: 2, failed: 1 },
  });
});

test('records numeric reported cost and tokens once per completed step', () => {
  const parser = createOpenCodeOutput();
  const step = { type: 'step_finish', part: { id: 'step1', cost: 0.0012, tokens: { input: 12, output: 3, reasoning: 2, cache: { read: 8, write: 0 } } } };
  parser.push(JSON.stringify(step) + '\n' + JSON.stringify(step) + '\n');
  parser.push(JSON.stringify({ type: 'step_finish', part: { id: 'step2', cost: 'invalid', tokens: { input: -1, output: 5 } } }));
  assert.deepEqual(parser.finish().usage, { steps: 2, costReported: true, costSteps: 1, tokenSteps: 1, costUSD: 0.0012, input: 12, output: 8, reasoning: 2, cacheRead: 8, cacheWrite: 0 });
});

test('an error event is preserved even if a CLI returned exit code zero', () => {
  const parser = createOpenCodeOutput();
  parser.push(JSON.stringify({ type: 'error', error: { message: 'Reconnect OpenCode Console to continue.' } }));
  const result = parser.finish();
  assert.equal(result.text, '');
  assert.match(result.error, /Reconnect/);
});

test('CLI progress and malformed output never masquerade as an assistant reply', () => {
  const parser = createOpenCodeOutput();
  parser.push('> assistant · model\n⚙ youtube_search\n');
  const result = parser.finish();
  assert.equal(result.text, '');
  assert.equal(result.malformed, true);
});
