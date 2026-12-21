// Enhance the generated log only. Keep the original rows if its markup changes.
(() => {
  const main = document.querySelector('main.mn');
  const rows = [...main.querySelectorAll(':scope > .act')];
  if (!rows.length) return;

  const icons = {
    Pause: 'M8 5v14M16 5v14',
    Start: 'M6 4l13 8-13 8Z',
    Reassign: 'M3 7h17l-4-4M21 17H4l4 4',
    Priority: 'M5 12l7-7 7 7M5 19l7-7 7 7',
    Policy: 'M4 7h6m4 0h6M4 17h10m4 0h2M10 4v6h4V4ZM14 14v6h4v-6Z',
    Coordinate: 'M4 4v10q0 4 4 4h12l-4-4m4 4-4 4M4 9h9l-4-4m4 4-4 4',
    Update: 'M4 19V5m0 14h16M8 14l4-5 3 3 5-7',
    Monitor: 'M2 12h5l3-8 4 16 3-8h5',
    Owner: 'M16 8a4 4 0 1 1-8 0 4 4 0 0 1 8 0M4 21v-2a8 5 0 0 1 16 0v2',
    Brief: 'M4 4h16v12H9l-5 4Z'
  };
  // Legacy entries have a topic and a direction, but no explicit event class.
  function classify(kind, text, owner) {
    if (kind === 'owner brief') return ['background','Brief'];
    if (owner) return ['background','Owner'];
    if (kind === 'wake' || /\bno action[.;]/i.test(text) || /^(?:first reading:|\w+ [−+-]\d|.{0,35}\b(?:tick|wake):)/i.test(text))
      return ['background','Monitor'];
    const action = /\b(told|asked|assigned|routed|launched|woke|resumed|restarted|moved|switched|reassigned|snoozed|paused|blocked|stopped|interrupted|broadcast|redirected|allocated|instructed|approved|requested|froze)\b/i.test(text);
    if (kind === 'update' || (!action && !['action','policy','priority','snooze','thread','model'].includes(kind)))
      return ['updates','Update'];
    if (kind === 'priority') return ['actions','Priority'];
    if (kind === 'snooze' || /\b(hold|pause[ds]?|freeze|snoozed|stopped)\b/i.test(text)) return ['actions','Pause'];
    if (/\b(moved|switched|reassigned|routed)\b/i.test(text)) return ['actions','Reassign'];
    if (/\b(launched|woke|start|restarted|resumed)\b/i.test(text)) return ['actions','Start'];
    return ['actions',kind === 'policy' ? 'Policy' : 'Coordinate'];
  }

  const entries = [];
  let day;
  for (const node of main.children) {
    if (node.matches('h2')) day = node;
    if (!node.matches('.act')) continue;
    const title = node.querySelector('[title]');
    const meta = node.querySelector('.dim');
    const time = node.querySelector('.at');
    if (!day || !title || !meta || !time) return;
    const [stream, kind, who] = meta.textContent.split(' · ');
    if (!who) return;
    const [view, label] = classify(kind, title.title, who === 'You decided');
    entries.push({node,day,stream,kind,view,label,time:time.textContent,text:title.title,meta});
  }

  const bar = document.createElement('div');
  bar.className = 'log-tools';
  bar.innerHTML = `<div role="group" aria-label="Activity">
    <button data-view="actions">Management actions</button>
    <button data-view="updates">Workstream updates</button>
    <button data-view="all">All activity</button></div>
    <select aria-label="Workstream"><option value="">All workstreams</option></select>
    <select aria-label="Category"><option value="">All categories</option></select>
    <span role="status"></span>`;
  const [streams, types] = bar.querySelectorAll('select');
  for (const name of [...new Set(entries.map(e=>e.stream))].sort())
    streams.add(new Option(name === 'all' ? 'Portfolio-wide' : name,name));

  const header = main.querySelector('header');
  header.querySelector('.wsh-chips')?.remove();
  header.after(bar);
  const policy = main.querySelector(':scope > .card');
  if (policy) {
    const details = document.createElement('details');
    details.className = 'log-policy';
    details.innerHTML = '<summary>How decisions are made</summary>';
    details.append(policy);
    main.append(details);
  }
  for (const e of entries) {
    const row = document.createElement('details');
    row.className = 'log-entry';
    row.innerHTML = `<summary>
      <svg aria-hidden="true" width="17" height="17" viewBox="0 0 24 24" stroke="currentColor" stroke-width="1.8" stroke-linejoin="round" stroke-linecap="round" fill="none"><path d="${icons[e.label]}"/></svg>
      <span class="log-copy"><span class="log-meta"></span><span class="log-title"></span></span>
      <time></time><span class="log-chevron" aria-hidden="true">›</span></summary>`;
    row.dataset.label = e.label;
    row.querySelector('time').textContent = e.time;
    row.querySelector('.log-meta').textContent = e.label + '  ·  ' + (e.stream === 'all' ? 'Portfolio-wide' : e.stream);
    const title = row.querySelector('.log-title');
    const parts = e.text.split(/(?<=[.!?])\s+/);
    const lead = e.view === 'actions' && parts.find(part =>
      /^(?:I )?(?:routed|moved|switched|paused|assigned|launched|resumed|told|restarted|stopped|interrupted)\b/i.test(part));
    title.textContent = lead || e.text;
    row.ontoggle = () => { title.textContent = row.open ? e.text : lead || e.text; };
    row.append(e.meta);
    e.node.replaceWith(row);
    e.node = row;
  }
  const empty = document.createElement('p');
  empty.className = 'dim';
  empty.textContent = 'No matching entries. Try All activity or another workstream.';
  bar.after(empty);
  const buttons = [...bar.querySelectorAll('button')];
  const days = new Set(entries.map(e=>e.day));
  let view;
  function filter() {
    let count = 0;
    for (const day of days) day.hidden = true;
    for (const e of entries) {
      e.node.hidden = (view !== 'all' && e.view !== view) ||
        (streams.value && streams.value !== e.stream) || (types.value && types.value !== e.label);
      if (!e.node.hidden) { e.day.hidden = false; count++; }
    }
    bar.querySelector('[role=status]').textContent = count + ' of ' + entries.length;
    empty.hidden = count !== 0;
  }
  function select(next) {
    view = next;
    for (const b of buttons) b.setAttribute('aria-pressed', b.dataset.view === view);
    types.length = 1;
    const subset = entries.filter(e=>view === 'all' || e.view === view);
    const labels = [...new Set(subset.map(e=>e.label))].sort();
    for (const label of labels) types.add(new Option(label,label));
    types.hidden = labels.length < 2;
    filter();
  }
  for (const b of buttons) b.onclick = () => select(b.dataset.view);
  streams.onchange = types.onchange = filter;
  select('actions');
})();
