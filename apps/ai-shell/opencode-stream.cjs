'use strict';

const { get } = require('node:http');
const { createInterface } = require('node:readline');

function subscribeToText({ url, headers }, signal, onText, onTool = () => {}) {
  return new Promise((resolve, reject) => {
    const request = get(url + '/api/event', {
      headers: { ...headers, Accept: 'text/event-stream' },
      signal,
    }, response => {
      if (response.statusCode !== 200 || !response.headers['content-type']?.startsWith('text/event-stream')) {
        response.destroy();
        resolve();
        return;
      }
      const lines = createInterface({ input: response });
      response.on('error', () => lines.close());
      lines.on('error', () => lines.close());
      lines.on('line', line => {
        if (signal.aborted || !line.startsWith('data:') || line.length > 65536) return;
        let event;
        try { event = JSON.parse(line.slice(5)); } catch { return; }
        if (event.type === 'session.text.delta' && typeof event.data?.delta === 'string') {
          onText(event.data.delta);
        }
        if (event.type === 'session.tool.called') onTool();
      });
      resolve(lines);
    });
    request.on('error', reject);
  });
}

module.exports = { subscribeToText };
