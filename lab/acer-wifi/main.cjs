const {app, BrowserWindow, ipcMain} = require('electron');
const {join} = require('node:path');
const fs = require('node:fs');
const net = require('node:net');
const {pbkdf2Sync} = require('node:crypto');
const name = fs.readFileSync(join(__dirname,'ssid'),'utf8');
let win;
app.whenReady().then(async () => {
  win = new BrowserWindow({fullscreen:true,autoHideMenuBar:true,backgroundColor:'#101921',
    webPreferences:{sandbox:true,contextIsolation:true,nodeIntegration:false,devTools:false,preload:join(__dirname,'preload.cjs')}});
  win.webContents.setWindowOpenHandler(()=>({action:'deny'}));
  win.webContents.on('will-navigate',e=>e.preventDefault());
  ipcMain.on('name',e=>{ e.returnValue = name; });
  ipcMain.handle('save', async (e,text) => {
    if (e.senderFrame !== win.webContents.mainFrame || typeof text !== 'string') return false;
    const hex = /^[0-9a-f]{64}$/i.test(text);
    if (!hex && (Buffer.byteLength(text)<8 || Buffer.byteLength(text)>63)) return false;
    const key = hex ? Buffer.from(text,'hex') : pbkdf2Sync(text,name,4096,32,'sha1');
    return await new Promise(resolve=>{
      const s = net.createConnection(join(__dirname,'enroll.sock'),()=>s.write(key,()=>key.fill(0)));
      s.setTimeout(30000,()=>s.destroy());
      s.on('data',data=>resolve(data.toString()==='ok'));
      s.on('error',()=>resolve(false));
      s.on('close',()=>resolve(false));
    });
  });
  await win.loadFile(join(__dirname,'index.html'));
  fs.writeFileSync('/run/anos-kiosk/enroll-ready','1');
});
