// Public shell only. Keep credentials and decrypted data in this tab's memory.
const html = `<!doctype html><html lang="en"><meta charset="utf-8">
<meta name="viewport" content="width=device-width,initial-scale=1">
<title>Portfolio</title>
<style>
*{box-sizing:border-box}body{background:#101214;color:#f4f5f6;font:16px/1.5 system-ui;margin:auto;max-width:950px;padding:20px 16px 70px;overflow-wrap:anywhere}
header,.row,nav{display:flex;align-items:center;justify-content:space-between;gap:8px}
h1{font-size:25px;letter-spacing:-.8px;margin:0}h2{font-size:18px;margin:25px 0 10px}
small,#notice,time{font-size:13px;color:#adb6bf}#notice{margin:6px 0 18px}
button,input{color:inherit;background:#24282c;border:0;padding:12px;border-radius:9px;font:inherit;cursor:pointer}
input{width:100%;margin:10px 0 16px}form{max-width:380px;margin:15vh auto}form button,button[aria-current=true]{color:#092b24;background:#8ce2c4}
nav{display:grid;grid-template-columns:repeat(4,1fr);gap:4px}nav button{font-size:14px;padding:12px 0}
article,details{background:#191c1f;border:1px solid #30353b;border-radius:13px;margin:10px 0;padding:15px}
summary{cursor:pointer}summary b{display:block;margin:4px 0}summary::marker{color:#8ce2c4}
.running,em{color:#8ce2c4;font-style:normal}p{margin:8px 0}progress{display:block;width:100%;accent-color:#8ce2c4;margin:12px 0}
.table{overflow:auto;margin:15px 0}table{border-collapse:collapse;font-size:14px}td,th{min-width:76px;max-width:330px;padding:7px;border-bottom:1px solid #333;text-align:left;overflow-wrap:normal}
td:first-child,th:first-child{min-width:140px;position:sticky;left:0;background:#191c1f}
section span+span,section a+a{margin-left:.35em}
section .schedule-row{padding:10px 0;border-bottom:1px solid #30353b}
select{color:inherit;background:#24282c;border:0;padding:10px;margin:10px 5px 0 0;max-width:100%;font:inherit}
section{font-size:15px}section h1{font-size:20px;margin-top:18px}#lock{font-size:14px}button:focus-visible,summary:focus-visible{outline:2px solid #8ce2c4}
</style>
<header><h1>Portfolio</h1><button hidden id="lock">Lock</button></header>
<div id="notice" role="status">Private · read only</div>
<form><label>Owner key<input type="password" autocomplete="current-password" required></label><button>Unlock</button></form>
<div id="reader" hidden><nav></nav><main></main></div><script src="/app.js"></script></html>`;

const js = String.raw`(() => {
  const $ = s => document.querySelector(s);
  const main = $("main"), notice = $("#notice");
  let state, version = "", key, token, busy = false, tab = "Overview";
  const encoder = new TextEncoder();
  const hash = s => crypto.subtle.digest("SHA-256", encoder.encode(s));
  const date = t => new Date(t * 1000).toLocaleString([], {month:"short",day:"numeric",hour:"numeric",minute:"2-digit"});
  function add(parent, tag, text, cls) {
    const node = document.createElement(tag);
    if (text != null) node.textContent = text;
    if (cls) node.className = cls;
    parent.append(node);
    return node;
  }

  // Rebuild only inert report content. Never attach source HTML, attributes or links.
  function report(parent, name) {
    const doc = new DOMParser().parseFromString(state.pages?.[name] ?? state.files[name], "text/html");
    function copy(from, to) {
      for (const n of from.childNodes) {
        if (n.nodeType === 3) { to.append(n.data); continue; }
        if (n.nodeType !== 1 || n.matches("script,style,svg,form,input,noscript,template,.ago,.ago-pri,.wsh-btns,.toggle>label,.gaxis")) continue;
        if (n.matches(".win")) {
          const label = doc.querySelector("label[for=" + [...n.classList].find(c=>/^w[0-9]+$/.test(c)) + "]");
          add(to,"h3",label?.textContent);
        }
        if (n.matches(".gb.fin")) { add(to,"small","Finish line met"); continue; }
        if (n.matches(".co")) { add(to,"small"," · Cost: " + n.textContent); continue; }
        if (n.matches(".seg[title]")) { add(to,"small",n.title + " "); continue; }
        if (n.matches("button")) {
          if (n.closest(".stream-heading")) add(to,"b",n.textContent);
          continue;
        }
        const tag = n.localName;
        if (tag === "table") copy(n, add(add(to,"div",null,"table"),"table"));
        else if (/^(p|h[1-4]|b|span|strong|br|small|ul|li|tr|td|th|thead|tbody|tfoot|div|details|summary)$/.test(tag)) {
          const el = add(to,tag);
          if (tag === "td" || tag === "th") el.colSpan = n.colSpan;
          if (n.matches(".gantt .gr")) el.className = "schedule-row";
          copy(n,el);
        } else copy(n,to);
      }
    }
    copy(doc.body, add(parent,"section"));
  }

  // Keep the legacy classification in step with the desktop. parity.mjs
  // compares the resulting ordered subsets, including equal timestamps.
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

  const filters = {view:"actions",stream:"",label:""};
  function changes() {
    const doc = new DOMParser().parseFromString(state.files["changelog.html"],"text/html");
    const entries = [...doc.querySelectorAll(".act")].map(row => {
      const text = row.querySelector("[title]").title;
      const meta = row.querySelector(".dim").textContent;
      const [stream,kind,who] = meta.split(" · ");
      const [view,label] = classify(kind,text,who === "You decided");
      return {text,meta,stream,view,label,time:row.querySelector(".at").textContent};
    });
    let index = 0, day = "";
    for (const el of doc.body.children) {
      if (el.matches("h2")) day = el.textContent;
      if (el.matches(".act")) entries[index++].day = day;
    }
    function select(field, title, options) {
      const menu = add(main,"select");
      menu.setAttribute("aria-label",title);
      for (const [value,label] of options) menu.add(new Option(label,value));
      if (!options.some(([v])=>v===filters[field])) filters[field] = options[0][0];
      menu.value = filters[field];
      menu.onchange = () => { filters[field] = menu.value; if (field==="view") filters.label=""; render(); };
    }
    const choices = items => [...new Set(items)].sort().map(v=>[v,v==="all"?"Portfolio-wide":v]);
    select("view","Activity",[["actions","Management actions"],["updates","Workstream updates"],["all","All activity"]]);
    select("stream","Workstream",[["","All workstreams"],...choices(entries.map(e=>e.stream))]);
    const subset = entries.filter(e=>filters.view==="all" || e.view===filters.view);
    select("label","Category",[["","All categories"],...choices(subset.map(e=>e.label))]);
    const shown = subset.filter(e=>(!filters.stream || filters.stream===e.stream) && (!filters.label || filters.label===e.label));
    add(main,"p",shown.length + " of " + entries.length);
    for (const e of shown) {
      const a = add(main,"article");
      add(a,"time",e.day + " · " + e.time + " · " + e.label);
      add(a,"p",e.text);
      add(a,"small",e.meta);
    }
    const policy = doc.querySelector(".card");
    if (policy) {
      const d = add(main,"details");
      add(d,"summary","How decisions are made");
      add(d,"p",policy.textContent);
    }
  }

  function render() {
    const open = new Set([...main.querySelectorAll("details[open]")].map(d => d.dataset.id));
    main.replaceChildren();
    for (const b of $("nav").children) b.setAttribute("aria-current", b.textContent === tab);
    const {workstreams, milestones} = state.view;
    if (tab === "Overview") {
      const groups = [...new Set(["Running","Idle","Closed","Paused","Snoozed","Queued", ...workstreams.map(w => w.group)])];
      for (const group of groups) {
        const list = workstreams.filter(w => w.group === group);
        if (group === "Running") list.sort((a,b)=>b.running-a.running || a.priority-b.priority);
        if (!list.length) continue;
        add(main, "h2", group + " · " + list.length, group === "Running" ? "running" : "");
        for (const w of list) {
          const d = add(main,"details");
          d.dataset.id = w.ws;
          const s = add(d,"summary");
          add(s,"b", w.label);
          add(s,"small", (w.policy && w.policy !== group ? w.policy + " · " : "") + (w.batch_pending ? "Batch pending · " : "") + w.running + " running · " + w.open_threads + " open · " + (w.total == null ? "No manager report" : w.done + "/" + w.total + " milestones"));
          d.ontoggle = () => {
            if (!d.open || d.children.length > 1) return;
            for (const m of milestones.filter(m => m.ws === w.ws))
              add(d,"p",m.status + " · " + m.name);
            report(d,"ws-" + w.ws + ".html");
          };
          d.open = open.has(w.ws);
        }
      }
    } else if (tab === "Quota") {
      add(main,"h2","Weekly quota remaining");
      add(main,"small","Measured " + date(state.quota.t));
      const labels = {claude_code:"Claude Code",codex:"Codex",gemini:"Gemini (agy)",claude_gpt_agy:"Claude/GPT (agy)"};
      const pace = new DOMParser().parseFromString(state.pages?.["report.html"] ?? state.files["report.html"],"text/html");
      for (const [name,q] of Object.entries(state.quota)) {
        if (!q || typeof q !== "object") continue;
        const a = add(main,"article"), row = add(a,"div",null,"row");
        const title = labels[name] || name.replaceAll("_"," ");
        add(row,"b",title);
        const sample = typeof q.as_of === "string" ? Date.parse(q.as_of)/1000 : q.as_of ?? state.quota.t;
        const stale = !Number.isFinite(sample) || Date.now()/1000 - sample > 1800 || q.reset <= Date.now()/1000;
        add(row,"em",q.remaining == null ? "Unknown" : q.remaining + "%");
        const bar = add(a,"progress");
        bar.max = 100;
        if (q.remaining != null) bar.value = q.remaining;
        const source = [...pace.querySelectorAll("table:first-of-type tr")].find(r=>r.cells[0]?.textContent===title);
        const risk = source?.querySelector(".risk");
        if (stale) add(a,"p","Unknown · Reading out of date");
        else if (risk) add(a,"p",[...risk.children].map(c=>c.textContent).join(" · "));
        add(a,"small","Sample " + date(sample) + (q.reset ? " · Resets " + date(q.reset) : ""));
      }
    } else if (tab === "Changes") {
      changes();
    } else {
      for (const [name,label] of [["report.html","Pace report"],["portfolio.html","Portfolio report"],["schedule.html","Schedule"]]) {
        if (!state.files[name]) continue;
        const d = add(main,"details");
        d.dataset.id = name;
        add(d,"summary",label);
        d.ontoggle = () => { if (d.open && d.children.length === 1) report(d,name); };
        d.open = open.has(name);
      }
    }
  }
  for (const name of ["Overview","Quota","Reports","Changes"]) {
    add($("nav"),"button",name).onclick = () => {tab = name; render(); window.scrollTo(0,0);};
  }
  async function refresh() {
    if (busy || !token) return;
    busy = true;
    try {
      const res = await fetch("/snapshot", {headers:{Authorization:"Bearer " + token,"If-None-Match":version},cache:"no-store"});
      if (res.status === 401 && state) return location.reload();
      if (!res.ok || (!state && res.status === 204)) throw Error();
      if (res.status === 200) {
        const packet = await res.json();
        const bytes = Uint8Array.from(atob(packet.data), c => c.charCodeAt(0));
        const raw = await crypto.subtle.decrypt({name:"AES-GCM",iv:bytes.slice(0,12),additionalData:encoder.encode(packet.version)},key,bytes.slice(12));
        state = await new Response(new Blob([raw]).stream().pipeThrough(new DecompressionStream("gzip"))).json();
        version = packet.version;
        main.dataset.generation = version;
        $("form").hidden = true;
        $("#reader").hidden = $("#lock").hidden = false;
        render();
      }
      const age = Date.now()/1000 - state.view.ts;
      notice.textContent = (age > 180 ? "Stale · " : "") + "Desktop snapshot " + date(state.view.ts);
    } catch {
      if (!state) token = null;
      notice.textContent = state ? "Offline · last snapshot " + date(state.view.ts) : "Unable to unlock. Check your key and connection.";
    } finally { busy = false; }
  }
  $("form").onsubmit = async e => {
    e.preventDefault();
    if (busy) return;
    const secret = $("input").value.trim();
    $("input").value = "";
    key = await crypto.subtle.importKey("raw",await hash("data:" + secret),"AES-GCM",false,["decrypt"]);
    token = Array.from(new Uint8Array(await hash("read:" + secret)),b=>b.toString(16).padStart(2,"0")).join("");
    await refresh();
  };
  $("#lock").onclick = () => location.reload();
  setInterval(() => { if (!document.hidden) refresh(); },30000);
  document.addEventListener("visibilitychange", () => { if (!document.hidden) refresh(); });
})();`;
export default {html, js};
