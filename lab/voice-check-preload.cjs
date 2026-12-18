const { contextBridge, ipcRenderer } = require('electron');
contextBridge.exposeInMainWorld('voice', {
  record: language => ipcRenderer.invoke('voice:record', language),
  acknowledge: data => ipcRenderer.invoke('voice:acknowledge', data),
  cancel: () => ipcRenderer.send('voice:cancel'),
  rate: correct => ipcRenderer.invoke('voice:rate', correct),
  finish: () => ipcRenderer.send('voice:finish'),
  onStatus: callback => ipcRenderer.on('voice:status', (_event, data) => callback(data)),
});
