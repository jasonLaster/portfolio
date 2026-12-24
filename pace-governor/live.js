// Keep the last usable page on screen while the server is busy or offline.
(() => {
  const one = s => document.querySelector(s);
  const all = s => [...document.querySelectorAll(s)];
  const notice = document.createElement('div');
  notice.setAttribute('role', 'status');
  notice.style.cssText = 'position:fixed;bottom:16px;right:20px;background:var(--card);padding:8px 12px;border:1px solid var(--line);border-radius:8px;z-index:20';
  notice.hidden = true;
  document.body.append(notice);
  let busy = false, manualInFlight = false, requested = false;
  const pace = location.pathname === '/report.html';
  function show(text) {
    notice.textContent = text;
    notice.hidden = !text;
  }
  function replace(doc) {
    const nav = doc.querySelector('nav.sb'), main = doc.querySelector('main.mn');
    // Old and new designs load different styles: navigate rather than swap across them.
    if (nav && main && main.classList.contains('v2') !== one('main.mn').classList.contains('v2')) { location.reload(); return; }
    if (!nav || !main || !main.children.length) throw Error('Incomplete page');
    const scroll = [scrollX, scrollY], side = one('nav.sb').scrollTop;
    const groups = new Map(all('.ws-group').map(d => [d.querySelector('summary').firstChild.data,d.open]));
    const expanded = new Map(all('.stream-heading button').map(b => [b.getAttribute('aria-controls'),b.getAttribute('aria-expanded')]));
    const view = one('.log-tools [aria-pressed=true]')?.dataset.view;
    const chgFilt = one('.filters button[aria-pressed=true]')?.dataset.f;
    const wsTab = one('.ws-tabs [role=tab][aria-selected=true]')?.dataset.tab;
    const msFilt = one('[data-ms-filter][aria-pressed=true]')?.dataset.msFilter;
    const filters = all('.log-tools select').map(s => s.value);
    const details = new Set(all('main details[open]').map(d => d.dataset.key || d.textContent));
    const windowId = one('.toggle input:checked')?.id;
    const budget = one('#spt')?.textContent === 'Budget';
    const openRows = new Set(all('tr.grp.open').map(r=>r.dataset.g));
    document.title = doc.title;
    one('nav.sb').replaceWith(nav);
    one('main.mn').replaceWith(main);
    for (const d of all('.ws-group')) {
      const key = d.querySelector('summary').firstChild.data;
      if (groups.has(key) && !d.querySelector('.on, [aria-current]')) d.open = groups.get(key);
    }
    nav.scrollTop = side;
    for (const b of all('.stream-heading button')) {
      const state = expanded.get(b.getAttribute('aria-controls'));
      if (state && b.getAttribute('aria-expanded') !== state) b.click();
    }
    if (window.initLog) {
      window.initLog();
      if (view) one('.log-tools [data-view="'+view+'"]')?.click();
      all('.log-tools select').forEach((s,i) => {
        if ([...s.options].some(o=>o.value===filters[i])) { s.value=filters[i]; s.onchange(); }
      });
    }
    if (window.initChgFilters) window.initChgFilters(chgFilt);
    if (window.initWsTabs) window.initWsTabs(wsTab, msFilt);
    for (const d of all('main details')) if (details.has(d.dataset.key || d.textContent)) d.open=true;
    if (pace) {
      // Rebind the two report controls using the scripts from the original report.
      for (const code of reportScripts) {
        const script = document.createElement('script');
        script.textContent = code;
        main.append(script);
        script.remove();
      }
      if (windowId) document.getElementById(windowId)?.click();
      if (budget) one('#spt')?.click();
      for (const row of all('tr.grp.exp')) if (openRows.has(row.dataset.g)) row.click();
    }
    document.dispatchEvent(new Event('portfolio-updated'));
    window.scrollTo(...scroll);
  }
  const reportScripts = pace ? all('main script').map(s=>s.textContent) : [];
  async function check(manual=false) {
    if (busy) { if (manual && !manualInFlight) requested=true; return; }
    if (!manual && document.hidden) return;
    busy=true;
    manualInFlight=manual;
    try {
      if (manual) show('Refreshing…');
      const res = await fetch('/api/changes?page='+encodeURIComponent(location.pathname)+(manual?'&refresh=1':''), {cache:'no-store'});
      if (!res.ok) throw Error();
      const status = await res.json();
      if (status.failed) { show('Refresh failed. Showing the last available data. Click Refresh to retry.'); return; }
      if (status.busy) return;
      if (manual || status.version !== one('main.mn').dataset.version) {
        if (!manual && (getSelection().toString() || one('select:focus'))) {
          show('New data available. Click Refresh to update now.');
          return;
        }
        const page = await fetch(location.href,{cache:'no-store'});
        if (!page.ok) throw Error();
        const doc = new DOMParser().parseFromString(await page.text(),'text/html');
        if (!doc.querySelector('main[data-version]')) throw Error();
        replace(doc);
      }
      show('');
    } catch { show('Update unavailable. Keeping this page and retrying.'); }
    finally {
      busy=false;
      if (requested) { requested=false; check(true); }
    }
  }
  document.addEventListener('click', e => {
    if (e.target.closest('a[href^="/refresh"]')) { e.preventDefault(); check(true); }
  });
  if (pace) {
    const updateAge = () => {
      const age = one('header .ago'), note = one('header .pace-note') || age?.previousElementSibling;
      if (note && (note.classList.contains('chip') || note.classList.contains('pace-note'))) {
        const stale = Date.now()/1000 - Number(age.dataset.ts) > 420;
        note.textContent = stale ? 'Stale · retrying' : 'Auto · 5 min';
        note.style.color = stale ? '#d97706' : '';
      }
    };
    setInterval(updateAge, 30000);
    updateAge();
  }
  document.addEventListener('visibilitychange',()=>check());
  window.addEventListener('focus',()=>check());
  window.addEventListener('pageshow',()=>check());
  setInterval(check,5000);
})();
