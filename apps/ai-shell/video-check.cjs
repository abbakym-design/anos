'use strict';

// Test a local, muted H.264 clip. No user page, key or network request is involved.
async function checkHardwareVideo(contents, timeoutMs = 8000) {
  const properties = {};
  let timeout;
  try {
    return await Promise.race([
      (async () => {
        contents.debugger.attach('1.3');
        contents.debugger.on('message', (_event, method, params) => {
          if (method !== 'Media.playerPropertiesChanged') return;
          for (const { name, value } of params.properties || []) {
            if (['kVideoDecoderName', 'kIsPlatformVideoDecoder'].includes(name)) properties[name] = value;
          }
        });
        await contents.debugger.sendCommand('Media.enable');
        await contents.executeJavaScript('document.querySelector("#video-check").play()');
        await new Promise(resolve => setTimeout(resolve, 1500));
        const frames = await contents.executeJavaScript('document.querySelector("#video-check").getVideoPlaybackQuality().totalVideoFrames');
        const decoder = properties.kVideoDecoderName || null;
        const platform = properties.kIsPlatformVideoDecoder;
        const status = frames > 0 && decoder && platform === 'true' ? 'hardware'
          : frames > 0 && decoder && platform === 'false' ? 'software' : 'unknown';
        return { status, decoder, platform: platform === 'true', frames };
      })(),
      new Promise(resolve => { timeout = setTimeout(() => resolve({ status: 'unknown', reason: 'timeout' }), timeoutMs); }),
    ]);
  } catch {
    return { status: 'unknown', reason: 'check-failed' };
  } finally {
    clearTimeout(timeout);
    if (!contents.isDestroyed()) {
      await contents.executeJavaScript('(() => { const video=document.querySelector("#video-check"); video.pause(); video.removeAttribute("src"); video.load(); })()').catch(() => {});
      if (contents.debugger.isAttached()) contents.debugger.detach();
    }
  }
}
module.exports = { checkHardwareVideo };
