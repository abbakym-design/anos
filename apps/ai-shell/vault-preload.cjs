'use strict';

const { contextBridge, ipcRenderer } = require('electron');
contextBridge.exposeInMainWorld('vault', {
  request: payload => ipcRenderer.invoke('vault:request', payload),
  network: (action, bssid, password) => ipcRenderer.invoke('vault:network', action, bssid, password),
  networkPaint: connected => ipcRenderer.invoke('vault:network-paint', connected),
  bootLog: () => ipcRenderer.invoke('vault:boot-log'),
  locale: () => ipcRenderer.invoke('vault:locale'),
});
