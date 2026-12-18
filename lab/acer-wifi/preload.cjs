const {contextBridge, ipcRenderer} = require('electron');
contextBridge.exposeInMainWorld('wifi', {
  name: ipcRenderer.sendSync('name'),
  save: text => ipcRenderer.invoke('save',text)
});
