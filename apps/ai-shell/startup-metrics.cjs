'use strict';
const { renameSync, writeFileSync } = require('node:fs');
const { join } = require('node:path');
const { uptime } = require('node:os');

function createStartupMetrics(directory, readBootSeconds = uptime) {
  const mainStartBootSeconds = readBootSeconds();
  let recorded = false;
  let chatRecorded = false;
  let uiRecorded = false;
  return sample => {
    // The setup screen may render long before Wi-Fi connects. Use IPC receipt
    // time after the enabled form has passed two renderer frames.
    if (sample?.kind === 'ui-ready') {
      if (uiRecorded || typeof sample.automatic !== 'boolean') return false;
      const at = readBootSeconds();
      if (at < mainStartBootSeconds) return false;
      const report = {
        version: 1, mainStartBootSeconds, uiReadyBootSeconds: at,
        automatic: sample.automatic,
        scope: 'Kernel uptime when the chat screen was actually shown, independent of OpenCode/VPN reachability.',
      };
      const destination = join(directory, 'ui-ready.json');
      const temporary = destination + '.' + process.pid + '.tmp';
      writeFileSync(temporary, JSON.stringify(report, null, 2), { mode: 0o600 });
      renameSync(temporary, destination);
      uiRecorded = true;
      return true;
    }
    if (sample?.kind === 'chat-ready') {
      if (chatRecorded || typeof sample.automatic !== 'boolean') return false;
      const report = {
        version: 1, mainStartBootSeconds, chatReadyBootSeconds: readBootSeconds(),
        automatic: sample.automatic,
        scope: 'Kernel uptime at visible chat with send enabled after gateway probe. No model request or physical display timing.',
      };
      const destination = join(directory, 'chat-ready.json');
      const temporary = destination + '.' + process.pid + '.tmp';
      writeFileSync(temporary, JSON.stringify(report, null, 2), { mode: 0o600 });
      renameSync(temporary, destination);
      chatRecorded = true;
      return true;
    }
    if (recorded || !sample || typeof sample.chatEnabled !== 'boolean') return false;
    const { rendererNowMs, inputReadyMs, firstContentfulPaintMs } = sample;
    const valid = value => typeof value === 'number' && Number.isFinite(value) && value >= 0 && value <= 600000;
    if (!valid(rendererNowMs) || !valid(inputReadyMs) || inputReadyMs > rendererNowMs) return false;
    if (firstContentfulPaintMs !== null && (!valid(firstContentfulPaintMs) || firstContentfulPaintMs > rendererNowMs)) return false;
    const received = readBootSeconds();
    const bootSeconds = rendererMs => Number((received - (rendererNowMs - rendererMs) / 1000).toFixed(6));
    const result = {
      version: 1, clock: 'kernel uptime; excludes firmware before kernel',
      mainStartBootSeconds,
      firstContentfulPaintBootSeconds: firstContentfulPaintMs === null ? null : bootSeconds(firstContentfulPaintMs),
      inputReadyBootSeconds: bootSeconds(inputReadyMs),
      chatEnabled: sample.chatEnabled,
      scope: 'Renderer first contentful paint and installed input handlers; physical scanout not measured',
    };
    if (result.inputReadyBootSeconds < mainStartBootSeconds) return false;
    const report = join(directory, 'startup-metrics.json');
    const temporary = report + '.' + process.pid + '.tmp';
    writeFileSync(temporary, JSON.stringify(result, null, 2), { mode: 0o600 });
    renameSync(temporary, report);
    recorded = true;
    return true;
  };
}
module.exports = { createStartupMetrics };
