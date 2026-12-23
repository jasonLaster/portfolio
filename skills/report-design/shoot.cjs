#!/usr/bin/env node
// Screenshot pages and measure what the design rules care about. No server, no visible browser.
// node shoot.cjs <outdir> name=/abs/file.html name2=http://127.0.0.1:8765/ [--open]
// Per page: 1100 and 390 px, light and dark. Prints page width (more than the viewport means sideways scroll),
// height, words visible before anything is opened, smallest text as drawn (SVG scaling included), requests, script errors.
// --open expands every <details> first. PLAYWRIGHT_CORE can name the module folder.
const fs = require('fs'), path = require('path'), H = process.env.HOME;
function find() {
  const tries = [process.env.PLAYWRIGHT_CORE, 'playwright-core'];
  const cache = H + '/.bun/install/cache';
  if (fs.existsSync(cache)) tries.push(...fs.readdirSync(cache).filter(d => /^playwright-core@[\d.]+@/.test(d)).sort((a, b) => b.localeCompare(a, 'en', { numeric: true })).map(d => path.join(cache, d)));
  for (const t of tries) { try { if (t) return require(t); } catch {} }
  throw Error('playwright-core not found; set PLAYWRIGHT_CORE to its folder');
}
const shell = () => {
  const root = H + '/Library/Caches/ms-playwright', num = d => +d.split('-').pop();
  const dir = fs.readdirSync(root).filter(d => d.startsWith('chromium_headless_shell-')).sort((a, b) => num(b) - num(a))[0];
  const sub = fs.readdirSync(path.join(root, dir)).find(d => d.startsWith('chrome'));
  return path.join(root, dir, sub, 'chrome-headless-shell');
};
(async () => {
  const args = process.argv.slice(2), open = args.includes('--open');
  const [out, ...pages] = args.filter(a => a !== '--open');
  fs.mkdirSync(out, { recursive: true });
  const browser = await find().chromium.launch({ executablePath: shell() });
  for (const arg of pages) {
    const cut = arg.indexOf('='), name = arg.slice(0, cut), target = arg.slice(cut + 1);
    for (const [width, theme] of [[1100, 'light'], [390, 'light'], [1100, 'dark'], [390, 'dark']]) {
      const context = await browser.newContext({ viewport: { width, height: 844 }, colorScheme: theme, deviceScaleFactor: width < 500 ? 2 : 1 });
      const page = await context.newPage(), errors = []; let requests = 0;
      page.on('pageerror', e => errors.push(e.message));
      page.on('request', r => { if (/^http/.test(r.url())) requests++; });
      await page.goto(/^http/.test(target) ? target : 'file://' + target);
      await page.evaluate(([t, o]) => { document.documentElement.dataset.theme = t; if (o) document.querySelectorAll('details').forEach(d => d.open = true); }, [theme, open]);
      await page.waitForTimeout(400);
      const seen = await page.evaluate(() => {
        const texts = [...document.querySelectorAll('body *')].filter(e => [...e.childNodes].some(n => n.nodeType === 3 && n.data.trim()) && e.getClientRects().length && !e.closest('script,style'));
        const size = e => { const s = parseFloat(getComputedStyle(e).fontSize), v = e.ownerSVGElement; return v && v.viewBox.baseVal.width ? s * v.getBoundingClientRect().width / v.viewBox.baseVal.width : s; };
        const main = document.querySelector('main') || document.body;
        return { width: document.documentElement.scrollWidth, height: document.documentElement.scrollHeight, words: main.innerText.split(/\s+/).filter(Boolean).length, minText: +Math.min(...texts.map(size)).toFixed(1) };
      });
      const flag = seen.width > width ? ' SIDEWAYS SCROLL' : '';
      console.log(`${name} ${width} ${theme}${flag}`, JSON.stringify(seen), `requests ${requests}`, errors.join(' | '));
      await page.screenshot({ path: path.join(out, `${name}-${width}-${theme}.png`), fullPage: true });
      await context.close();
    }
  }
  await browser.close();
})();
