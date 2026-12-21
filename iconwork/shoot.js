// electron shoot.js <svg> <png>: renders an svg to a 1024 transparent png
const { app, BrowserWindow } = require('electron'); const fs = require('fs');
app.disableHardwareAcceleration && 0;
app.whenReady().then(async () => {
  const [svg, out] = process.argv.slice(-2);
  const w = new BrowserWindow({ width: 1024, height: 1024, show: false, transparent: true, frame: false, useContentSize: true, webPreferences: { offscreen: false } });
  await w.loadURL('data:text/html,' + encodeURIComponent(`<body style="margin:0;background:transparent">${fs.readFileSync(svg, 'utf8')}</body>`));
  await new Promise(r => setTimeout(r, 600));
  const img = await w.webContents.capturePage();
  const s = img.getSize(); fs.writeFileSync(out, (s.width === 1024 ? img : img.resize({ width: 1024, height: 1024, quality: 'best' })).toPNG());
  app.exit(0);
});
