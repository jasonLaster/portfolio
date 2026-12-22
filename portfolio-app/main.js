const { app, BrowserWindow, Menu, shell } = require('electron');
const path = require('path'), fs = require('fs'), http = require('http');
const BASE = 'http://127.0.0.1:' + Number(process.env.PORTFOLIO_PORT || 8765);
let WS = [];
async function updateMenu() {
  try {
    const res = await fetch(BASE + '/api/snapshot');
    const { workstreams } = await res.json();
    const next = workstreams.map(w => [w.ws, w.label || w.ws]);
    if (JSON.stringify(next) === JSON.stringify(WS)) return;
    WS = next;
    menu();
  } catch { /* Retain the last menu while the local server restarts. */ }
}
const stateFile = path.join(app.getPath('userData'), 'window.json');
let win = null, pending = null;

// onco-portfolio://ws/example -> /ws-example.html ; onco-portfolio://report ; onco-portfolio:// -> /
function toUrl(link) {
  try {
    const u = new URL(link); const parts = [u.hostname, ...u.pathname.split('/')].filter(Boolean);
    if (!parts.length) return BASE + '/';
    if (parts[0] === 'ws' && /^[a-z0-9_-]+$/.test(parts[1] || '')) return `${BASE}/ws-${parts[1]}.html`;
    if (parts[0] === 'report') return BASE + '/report.html';
    if (parts[0] === 'refresh') return BASE + '/refresh';
    if (/^ws-[a-z0-9_-]+$/.test(parts[0])) return `${BASE}/${parts[0]}.html`;
  } catch (e) {}
  return BASE + '/';
}
function ping(cb) { http.get(BASE + '/api/snapshot', r => { r.resume(); cb(true); }).on('error', () => cb(false)); }
function go(url) { if (!win) { pending = url; return; } win.show(); win.focus(); load(url); }
function load(url) {
  ping(up => {
    if (up) return win.loadURL(url);
    win.loadURL('data:text/html,' + encodeURIComponent('<body style="font:15px system-ui;padding:40px;background:#111;color:#ddd"><h2>Portfolio server is not running</h2><p>Waiting for the local server … retrying.</p><p>To start it: <code>python3 pace-governor/server.py</code></p></body>'));
    setTimeout(() => load(url), 4000);
  });
}
function create() {
  let b = { width: 1280, height: 900 };
  try { b = { ...b, ...JSON.parse(fs.readFileSync(stateFile, 'utf8')) }; } catch (e) {}
  win = new BrowserWindow({ ...b, title: 'Portfolio', backgroundColor: '#0f1011', titleBarStyle: 'hiddenInset', trafficLightPosition: { x: 16, y: 14 }, webPreferences: { contextIsolation: true } });
  win.webContents.on("did-finish-load", updateMenu);
  const save = () => { try { fs.writeFileSync(stateFile, JSON.stringify(win.getBounds())); } catch (e) {} };
  win.on('resize', save); win.on('move', save); win.on('closed', () => { win = null; });
  win.webContents.setWindowOpenHandler(({ url }) => { if (url.startsWith(BASE)) { load(url); } else shell.openExternal(url); return { action: 'deny' }; });
  win.webContents.on('will-navigate', (e, url) => { if (!url.startsWith(BASE) && !url.startsWith('data:')) { e.preventDefault(); shell.openExternal(url); } });
  load(process.env.START || pending || BASE + '/'); pending = null;
  if (process.env.SHOT) win.webContents.once('did-finish-load', () => setTimeout(() => win.webContents.capturePage().then(i => { fs.writeFileSync(process.env.SHOT, i.toPNG()); app.exit(0); }), 1500));
}
function refreshCurrentPage() {
  if (!win) return create();
  const page = win.webContents;
  if (!page.getURL().startsWith(BASE + '/')) return load(BASE + '/');
  page.executeJavaScript("document.querySelector('a[href^=\"/refresh\"]')?.click()")
    .catch(() => page.reload());
}
function menu() {
  const nav = WS.map(([id, label], i) => ({ label, accelerator: i < 9 ? `CmdOrCtrl+${i + 1}` : undefined, click: () => go(`${BASE}/ws-${id}.html`) }));
  Menu.setApplicationMenu(Menu.buildFromTemplate([
    { role: 'appMenu' },
    { label: 'Go', submenu: [{ label: 'Portfolio', accelerator: 'CmdOrCtrl+0', click: () => go(BASE + '/') }, { label: 'Pace report', accelerator: 'CmdOrCtrl+Shift+P', click: () => go(BASE + '/report.html') }, { type: 'separator' }, ...nav, { type: 'separator' }, { label: 'Back', accelerator: 'CmdOrCtrl+[', click: () => win && win.webContents.goBack() }, { label: 'Forward', accelerator: 'CmdOrCtrl+]', click: () => win && win.webContents.goForward() }, { label: 'Refresh data (regenerate)', accelerator: 'CmdOrCtrl+Shift+R', click: refreshCurrentPage }] },
    { role: 'editMenu' }, { role: 'viewMenu' }, { role: 'windowMenu' }]));
}
if (!app.requestSingleInstanceLock()) app.quit();
app.on('second-instance', (e, argv) => { const l = argv.find(a => /^(onco-)?portfolio:/.test(a)); go(l ? toUrl(l) : win ? win.webContents.getURL() : BASE + '/'); });
app.on('open-url', (e, link) => { e.preventDefault(); go(toUrl(link)); });
app.setAsDefaultProtocolClient('onco-portfolio'); app.setAsDefaultProtocolClient('portfolio');
app.whenReady().then(() => { menu(); create(); setInterval(updateMenu, 10000); });
app.on('activate', () => { if (!win) create(); });
app.on('window-all-closed', () => { if (process.platform !== 'darwin') app.quit(); });
