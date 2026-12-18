'use strict';
// Diagnostic copy of the real shell: play a visible local clip during MCP/model work.
const { app } = require('electron');
const { writeFileSync } = require('node:fs');
const { join } = require('node:path');
const work = process.env.RUNTIME_DIRECTORY;
if (!work || !process.argv.some(x => ['--agent-smoke', '--mcp-smoke'].includes(x))) throw new Error('Load test arguments required');
let contents, timer, finishing = false;
const decoder = {};
async function sample() {
  if (!contents || contents.isDestroyed()) return;
  const video = await contents.executeJavaScript('(() => { const v=document.querySelector("#video-check"),q=v.getVideoPlaybackQuality(); return {frames:q.totalVideoFrames,dropped:q.droppedVideoFrames,paused:v.paused,error:v.error?.code || null,width:v.videoWidth,height:v.videoHeight}; })()');
  writeFileSync(join(work, 'video-load.json'), JSON.stringify({ decoder, video }), { mode: 0o600 });
}
app.once('browser-window-created', (_event, win) => {
  contents = win.webContents;
  contents.once('did-finish-load', async () => {
    try {
      contents.debugger.attach('1.3');
      contents.debugger.on('message', (_event, method, params) => {
        if (method !== 'Media.playerPropertiesChanged') return;
        for (const { name, value } of params.properties || []) {
          if (['kVideoDecoderName', 'kIsPlatformVideoDecoder'].includes(name)) decoder[name] = value;
        }
      });
      await contents.debugger.sendCommand('Media.enable');
      await contents.executeJavaScript('(() => { const v=document.querySelector("#video-check"); Object.assign(v.style,{position:"fixed",left:"20px",top:"80px",width:"360px",height:"203px",opacity:"1",zIndex:"100"}); return v.play(); })()');
      await sample();
      timer = setInterval(() => sample().catch(() => {}), 250);
    } catch { writeFileSync(join(work, 'video-load.json'), JSON.stringify({ error: 'video-load-failed' }), { mode: 0o600 }); }
  });
});
app.on('before-quit', event => {
  if (finishing) return;
  finishing = true;
  event.preventDefault();
  clearInterval(timer);
  sample().catch(() => {}).finally(() => app.quit());
});
require('/opt/anos/apps/ai-shell/main.cjs');
