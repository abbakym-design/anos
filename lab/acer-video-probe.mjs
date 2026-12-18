#!/usr/bin/env node
// Проба воспроизведения YouTube на устройстве: состояние плеера и качество декодирования.
const list = await (await fetch('http://127.0.0.1:9222/json/list')).json();
const page = list.find(t => t.url.includes('youtube.com/watch'));
if (!page) { console.log('страница просмотра не найдена'); process.exit(1); }
const ws = new WebSocket(page.webSocketDebuggerUrl);
await new Promise(r => ws.addEventListener('open', r, { once: true }));
const send = (method, params = {}) => new Promise(resolve => {
  const id = Math.floor(Math.random() * 1e6);
  const handler = event => {
    const message = JSON.parse(event.data);
    if (message.id === id) { ws.removeEventListener('message', handler); resolve(message); }
  };
  ws.addEventListener('message', handler);
  ws.send(JSON.stringify({ id, method, params }));
});
const probe = `(() => {
  const video = document.querySelector('#movie_player video') || document.querySelector('video');
  if (!video) return { error: 'видео не найдено' };
  const quality = video.getVideoPlaybackQuality ? video.getVideoPlaybackQuality() : null;
  return {
    paused: video.paused,
    currentTime: Number(video.currentTime.toFixed(2)),
    duration: Number((video.duration || 0).toFixed(1)),
    width: video.videoWidth,
    height: video.videoHeight,
    readyState: video.readyState,
    totalVideoFrames: quality?.totalVideoFrames ?? null,
    droppedVideoFrames: quality?.droppedVideoFrames ?? null,
    title: document.title.slice(0, 60),
  };
})()`;
for (let i = 0; i < 3; i += 1) {
  const reply = await send('Runtime.evaluate', { expression: probe, returnByValue: true });
  console.log(JSON.stringify(reply.result?.result?.value));
  await new Promise(r => setTimeout(r, 4000));
}
ws.close();
