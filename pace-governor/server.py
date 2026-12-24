#!/usr/bin/env python3
"""Local portfolio app: http://127.0.0.1:8765  (stdlib only, localhost only).
Serves local reports and the SQLite snapshot API.
and /api/changes for coalesced refreshes and change detection."""
import hashlib, pathlib, contextlib
import re, http.server, socketserver, os, subprocess, json, sqlite3, time, threading, urllib.parse
from storage import GOV, CODE, DB, config, ROOT
import maintenance
import ui
import sys, html as markup
LOCK = threading.Lock()
LOGO = "<svg viewBox='-14.7 -14.7 29.3 29.3'><polygon points='3.98,-2.30 3.98,2.30 0.00,4.60 -3.98,2.30 -3.98,-2.30 -0.00,-4.60' fill='currentColor' opacity='.95' stroke-linejoin='round'/><polygon points='13.05,-2.30 13.05,2.30 9.07,4.60 5.08,2.30 5.08,-2.30 9.07,-4.60' fill='currentColor' opacity='.62' stroke-linejoin='round'/><polygon points='8.52,5.55 8.52,10.15 4.53,12.45 0.55,10.15 0.55,5.55 4.53,3.25' fill='currentColor' opacity='.4' stroke-linejoin='round'/><polygon points='-0.55,5.55 -0.55,10.15 -4.53,12.45 -8.52,10.15 -8.52,5.55 -4.53,3.25' fill='currentColor' opacity='.24' stroke-linejoin='round'/><polygon points='-5.08,-2.30 -5.08,2.30 -9.07,4.60 -13.05,2.30 -13.05,-2.30 -9.07,-4.60' fill='none' stroke='currentColor' stroke-opacity='.3' stroke-width='.9' stroke-linejoin='round'/><polygon points='-0.55,-10.15 -0.55,-5.55 -4.53,-3.25 -8.52,-5.55 -8.52,-10.15 -4.53,-12.45' fill='none' stroke='currentColor' stroke-opacity='.3' stroke-width='.9' stroke-linejoin='round'/><polygon points='8.52,-10.15 8.52,-5.55 4.53,-3.25 0.55,-5.55 0.55,-10.15 4.53,-12.45' fill='none' stroke='currentColor' stroke-opacity='.3' stroke-width='.9' stroke-linejoin='round'/></svg>"
def dot(state):
    c = {"run":"#4cb782","idle":"#8a8f98","stall":"#eb5757","done":"#5e6ad2"}.get(state, "#8a8f98")
    if state == "run": return f"<svg class=dot viewBox='0 0 12 12'><circle cx='6' cy='6' r='5' fill='none' stroke='{c}' stroke-width='1.5'/><circle cx='6' cy='6' r='2.5' fill='{c}'/></svg>"
    if state == "done": return f"<svg class=dot viewBox='0 0 12 12'><circle cx='6' cy='6' r='5.5' fill='{c}'/><path d='M3.5 6.2l1.8 1.8 3.3-3.6' stroke='#fff' stroke-width='1.3' fill='none'/></svg>"
    if state == "snooze": return f"<svg class=dot viewBox='0 0 12 12'><path d='M8.6 7.6A4 4 0 0 1 4.4 3.4a4 4 0 1 0 4.2 4.2z' fill='#8a8f98'/></svg>"
    if state == "stall": return f"<svg class=dot viewBox='0 0 12 12'><circle cx='6' cy='6' r='5' fill='none' stroke='{c}' stroke-width='1.5'/><path d='M6 3.3v3.2M6 8.3v.3' stroke='{c}' stroke-width='1.4'/></svg>"
    return f"<svg class=dot viewBox='0 0 12 12'><circle cx='6' cy='6' r='5' fill='none' stroke='{c}' stroke-width='1.5' stroke-dasharray='2 2'/></svg>"
from storage import threads
GROUP_ORDER = ("Running", "Idle", "Closed", "Paused", "Snoozed", "Queued", "Unknown")
ICON_EMOJI = {"layers":"🗂️", "test-tubes":"🧪", "refresh-cw":"🔄", "megaphone":"📣",
              "flask-conical":"⚗️", "gauge":"🎛️", "sigma":"∑", "database":"🗄️"}
FALLBACKS = {}
def stream_settings():
    settings = {w["id"]: w for w in config()["workstreams"]}
    return settings

def stream_icons(settings):
    icons = {}
    managers = {w["managers"][0][1]: key for key, w in settings.items() if w.get("managers")}
    groups = {}
    wanted = {g for w in settings.values() for g in w.get("groups", [])}
    try:
        db = threads()
        try:
            ids = ",".join("?" for _ in managers)
            names = ",".join("?" for _ in wanted)
            query = f"""select thread_id,title,json_extract(payload_json,'$.group')
                from orchestration_v2_projection_threads where deleted_at is null
                and (thread_id in ({ids}) or json_extract(payload_json,'$.group.name') in ({names}))
                order by updated_at desc"""
            for tid, title, raw in db.execute(query, [*managers, *wanted]):
                if tid in managers:
                    prefix = (title or "").split(maxsplit=1)
                    if prefix and len(prefix[0]) <= 12 and re.match(r"[🀀-🫿☀-➿]", prefix[0]):
                        icons[managers[tid]] = prefix[0]
                if raw:
                    group = json.loads(raw)
                    icon = group.get("icon") or {}
                    if not isinstance(icon, dict): continue
                    emoji = ICON_EMOJI.get(icon.get("name")) or icon.get("emoji")
                    if emoji: groups.setdefault(group.get("name"), emoji)
        finally:
            db.close()
    except (sqlite3.Error, ValueError):
        pass
    for key, w in settings.items():
        match = next((groups[g] for g in w.get("groups", []) if g in groups), None)
        icons[key] = w.get("emoji") or icons.get(key) or match or FALLBACKS.get(key, "📁")
    return icons

def sidebar(path):
    settings = config()
    manager = ""
    if settings.get("managerThread") and settings.get("env"):
        target = "/".join(urllib.parse.quote(settings[k], safe="") for k in ("env","managerThread"))
        manager = f"<a class='it' href='t3code://threads/{target}'>Ask the manager ↗</a>"
    streams = stream_settings()
    icons = stream_icons(streams)
    rows = snap_rows()
    last = max((r["ts"] for r in rows.values()), default=time.time())
    it = lambda href, label, n, st, on: f"<a class='it{' on' if on else ''}' href='{href}'>{dot(st) if st else ''}<span class=grow>{label}</span><span class=n>{n}</span></a>"
    grouped = {label: [] for label in GROUP_ORDER}
    for key, row in rows.items():
        if key not in streams: continue
        group = overview_group(streams[key], row)
        grouped[group].append((-row["running"] if group == "Running" else 0, row["priority"], key))
    ws = ""
    for group, items in grouped.items():
        if not items: continue
        links = ""
        expanded = group == "Running"
        for _, priority, key in sorted(items):
            w = streams[key]
            target = f"/ws-{key}.html"
            expanded |= path == target
            label = w["name"]
            emoji = icons[key]
            if label.startswith(emoji): label = label[len(emoji):].strip()
            text = f"<span class='ws-icon' aria-hidden='true'>{markup.escape(emoji)}</span>{markup.escape(label)}"
            links += it(target, text, priority, None, path == target)
        ws += f"""<details class="ws-group"{' open' if expanded else ''}>
<summary>{group}<span>{len(items)}</span></summary>{links}</details>"""
    return f"<nav class=sb><div class=navbtns><button onclick='history.back()' title='Back'>←</button><button onclick='history.forward()' title='Forward'>→</button></div><a class=brand href='/'>{LOGO}Portfolio</a><h6>Views</h6>{it('/', 'Overview', '', None, path in ('/', '/portfolio.html'))}{it('/report.html', 'Quota & pace', '', None, path == '/report.html')}{it('/changelog.html', 'Changelog', '', None, path == '/changelog.html')}<h6>Workstreams</h6>{ws}<div class=grow></div>{manager}<div class=foot><span class=ago data-ts='{int(last or time.time())}'>Updated …</span> · <a href='/refresh' style='color:inherit'>Refresh</a></div></nav>"
CSS = open(os.path.join(CODE, "shell.css")).read() if os.path.exists(os.path.join(CODE, "shell.css")) else ""

import re, datetime
try: from zoneinfo import ZoneInfo
except Exception: ZoneInfo = None
def _chip(txt, extra="", title=""):
    t = f" title='{title}'" if title else ""
    return f"<span class='chip{(' ' + extra) if extra else ''}'{t}>{txt}</span>"
def rehead(html, mtime):
    """One consistent single-row header: title, compact chips, relative 'updated' time, icon-only links. Display only; page generators are untouched."""
    ago = f"<a class='chip ago' href='/refresh' title='Refresh now' data-ts='{int(mtime)}'>Updated …</a>"
    m = re.search(r"<header class='wsh'>.*?</header>", html, re.S)
    if m:  # workstream page
        h = m.group(0)
        title = re.search(r"<h1>(.*?)</h1>", h, re.S).group(1)
        chips = []
        for cls, attrs, body in re.findall(r"<span class='chip([^']*)'([^>]*)>(.*?)</span>", h, re.S):
            if "dim" in cls: continue  # absolute time chip, replaced by the relative one
            mm = re.match(r"Priority (\d+)(.*)", body)
            if mm: chips.append(_chip(f"P{mm.group(1)}", "", "Priority " + mm.group(1) + (" (set by you)" if "set by you" in mm.group(2) else " (inferred, awaiting owner)"))); continue
            mm = re.match(r"Report L(\d)\s*·\s*(.*)", body)
            if mm: chips.append(_chip(f"L{mm.group(1)} {mm.group(2)}", "", "Report completeness")); continue
            mm = re.match(r"(\d+) agent-h this week · ([\d.]+) today", body)
            if mm: chips.append(_chip(f"{mm.group(1)} h wk · {mm.group(2)} today", "", "Agent-hours this week · today")); continue
            mm = re.match(r"(\d+/\d+) done · ~(.*) left", body)
            if mm: chips.append(_chip(f"{mm.group(1)} · ~{mm.group(2)} left", "", "Milestones done · estimated time left")); continue
            chips.append(f"<span class='chip'{attrs}>{body}</span>")
        btns = "".join(f"<a class='btn ico{' pri' if i == 0 else ''}' href='{href}' title='{re.sub(r'^Open ', '', re.sub(r' ↗$', '', label)).strip()}'>↗</a>" for i, (href, label) in enumerate(re.findall(r"<a class='btn[^']*' href='([^']*)'[^>]*>(.*?)</a>", h, re.S)))
        new = f"<header class='wsh'><div class='wsh-row'><h1>{title}</h1><div class='wsh-chips'>{''.join(chips)}</div><span class='grow'></span>{ago}<div class='wsh-btns'>{btns}</div></div></header>"
        return html.replace(h, new, 1)
    m = re.search(r"<h1>(Overview|Pace report)</h1>\s*<div class='sub'>(.*?)</div>", html, re.S)
    if m:
        chips = []
        sub = m.group(2)
        pa = re.search(r"priorities as of ([\d-]+ [\d:]+ [AP]M) PT", sub)
        if pa and ZoneInfo:
            try:
                d = datetime.datetime.strptime(pa.group(1), "%Y-%m-%d %I:%M %p").replace(tzinfo=ZoneInfo("America/Los_Angeles"))
                chips.append(f"<span class='chip ago-pri' data-ts='{int(d.timestamp())}' data-pre='Priorities set ' title='Top three set by you'></span>")
            except Exception: pass
        for part in sub.split("·")[1:] if m.group(1) == "Pace report" else []:
            chips.append(_chip(part.strip()))
        if m.group(1) == "Overview": chips.append(_chip("Quota and pace →").replace("<span", "<a href='report.html'").replace("</span>", "</a>"))
        new = f"<header class='wsh'><div class='wsh-row'><h1>{m.group(1)}</h1><div class='wsh-chips'>{''.join(chips)}</div><span class='grow'></span>{ago}</div></header>"
        return html.replace(m.group(0), new, 1)
    return html

def pending_batches():
    """Local batch-markers.json maps stream IDs to job directory globs."""
    import glob
    try:
        jobs = json.loads((pathlib.Path(GOV) / "batch-markers.json").read_text())
    except (ValueError, OSError):
        return set()
    pending = set()
    if not isinstance(jobs, dict): return pending
    for key, pattern in jobs.items():
        if not isinstance(pattern, str): continue
        for folder in glob.glob(os.path.expanduser(pattern)):
            for stage in ("read", "audit"):
                marker = pathlib.Path(folder) / (stage + "-batch.json")
                try:
                    # Ignore abandoned submissions after the 24-hour batch window.
                    stamp = marker.stat().st_mtime
                    if not 0 <= time.time() - stamp < 86400: continue
                    job = json.loads(marker.read_text())
                    if not isinstance(job, dict): continue
                    if stage == "audit":
                        if not job.get("complete") or not job.get("ids"): continue
                        result = marker.with_name("audit.json")
                        if result.exists() and result.stat().st_mtime >= stamp: continue
                    elif not job.get("id"): continue
                    pending.add(key)
                except (OSError, ValueError):
                    continue
    return pending

def activity(row):
    parts = [f"{row['running']} running"] if row["running"] else []
    if row.get("batch_pending"): parts.append("Batch pending")
    return " · ".join(parts)

def snap_rows():
    try:
        c = sqlite3.connect(f"file:{DB}?mode=ro", uri=True); c.row_factory = sqlite3.Row
        last = c.execute("select max(ts) from snapshots").fetchone()[0]
        pending = pending_batches()
        return {r["ws"]: dict(r, batch_pending=r["ws"] in pending) for r in c.execute("select * from snapshots where ts=?", (last,))}
    except Exception: return {}
def _esc(t): return t.replace("&", "&amp;").replace("<", "&lt;")
def questions(rows, names):
    """Display-layer suggestions from the live snapshot. Each: id, question, context, my take."""
    qs = []; by = sorted(rows.values(), key=lambda r: r["priority"])
    for r in by:
        n = names.get(r["ws"], r["ws"])
        higher = [x for x in by if x["priority"] < r["priority"]]
        if r["running"] > 0 and r["priority"] > 3 and not any(activity(x) for x in higher):
            qs.append((f"promote:{r['ws']}", f"Lift {n} (P{r['priority']}) to the top for now?",
                f"It is the only workstream running: {r['running']} running, {r['open_threads']} open threads. All {len(higher)} higher-priority streams are idle.",
                "Yes, short term. Show it first while it is the only live work, keep the standing priority at P%d, and let the list fall back to priority order as soon as a higher stream starts." % r["priority"]))
        if r["state"] == "stall" and not activity(r):
            qs.append((f"stall:{r['ws']}", f"{n}: resume or close the quiet threads?",
                f"{r['open_threads']} open threads have gone quiet and nothing ran in the last 24 h.",
                "Close them unless a result is due this week. Idle open threads still look like work on this board and hide what is really running."))
        if r["priority"] <= 3 and not activity(r) and r["state"] != "done" and r.get("eta_hours") and r["eta_hours"] <= 4:
            qs.append((f"nudge:{r['ws']}", f"Start the next milestone on {n} (P{r['priority']})?",
                f"Nothing is running, and the manager estimates about {r['eta_hours']:.0f} h of work left ({r['done']}/{r['total']} done).",
                "Yes. It is a top-three stream and close to done, so finishing it is the cheapest win on the board."))
    order = {"promote": 0, "stall": 1, "nudge": 2}
    qs.sort(key=lambda q: order[q[0].split(":")[0]])
    return qs[:3]
def planned_group(settings):
    # Paused, queued and snoozed share a snapshot code. Only the owner can close a stream.
    for flag, label in (("closed", "Closed"), ("paused", "Paused"), ("pending", "Queued"),
                        ("snoozedUntil", "Snoozed")):
        if settings.get(flag): return label
    return None

def overview_group(settings, row):
    # A hold can coexist with an in-flight run. Keep the hold visible on the row.
    if row and activity(row): return "Running"
    policy = planned_group(settings)
    if policy: return policy
    if not row: return "Unknown"
    if row["state"] == "snooze": return "Snoozed"
    return "Idle"


def reshape_overview(html):
    rows = snap_rows()
    s1 = re.search(r"<h2>1\.[^<]*</h2>", html)
    if not s1 or not rows: return html
    # The report author may rename or omit the notes. Groups are independent.
    g0 = re.search(r"<h2>((?:Governor|Portfolio manager)['’]s read)[^<]*</h2>", html, re.I)
    g_end = re.search(r"<h2>3\.", html)
    gov_block = ""
    heading = "Governor's read"
    if g0 and g_end and g0.start() < g_end.start():
        gov_block = html[g0.start():g_end.start()]
        heading = g0[1]
        html = html[:g0.start()] + html[g_end.start():]
    streams = config()["workstreams"]
    settings = {w["id"]: w for w in streams}
    t0 = html.index("<table>", html.index(s1.group(0))); t1 = html.index("</table>", t0)
    tbl = html[t0:t1]; head_end = tbl.index("</tr>") + 5
    groups = {k: [] for k in GROUP_ORDER}
    names = {}
    for rw in re.findall(r"<tr>.*?</tr>", tbl[head_end:], re.S):
        m = re.search(r"href='ws-([\w-]+)\.html'>(.*?)</a>", rw)
        wid = m.group(1) if m else None
        if m: names[wid] = re.sub(r"<.*?>", "", m.group(2)).replace("&amp;", "&")
        r = rows.get(wid)
        group = overview_group(settings.get(wid, {}), r)
        order = (0, 999)
        if r:
            running, opened = r["running"], r["open_threads"]
            order = (-running if group == "Running" else 0, r["priority"])
            policy = planned_group(settings.get(wid, {}))
            if activity(r):
                rw = re.sub(r"<td style='color:[^']+' title='[^']*'><b>.*?</b>",
                            f"<td style='color:#16a34a' title='{activity(r)}'><b>●</b>", rw, count=1)
            def state_text(match):
                label = match[2]
                if group in ("Paused", "Closed", "Queued"):
                    label = {"Paused": "paused by owner", "Closed": "closed by owner", "Queued": "not started"}[group]
                if activity(r):
                    label = activity(r) + (f" · {policy.lower()}" if policy else "")
                if (running or opened) and " open" not in label:
                    label += f" · {opened} open"
                return match[1] + label + match[3]
            rw = re.sub(r"(<div class='dim' style='font-size:11px;color:inherit'>)(.*?)(</div>)", state_text, rw, 1, flags=re.S)
            if group == "Running" and r["priority"] > 3:
                rw = rw.replace("<td class='num'><b>", "<td class='num lifted'><b>", 1)
        groups[group].append((order, rw))

    tbl2 = tbl[:head_end].replace(">Priority</th>", ">Standing priority</th>")
    span = tbl2.count("<th")
    for label, items in groups.items():
        if not items: continue
        target = "streams-" + label.lower()
        expanded = label == "Running"
        hidden = "" if expanded else " hidden"
        tbl2 += f"""<tbody class="stream-heading"><tr><th colspan="{span}">
<button type="button" aria-expanded="{str(expanded).lower()}" aria-controls="{target}"
 onclick="const rows=document.getElementById(this.getAttribute('aria-controls'));rows.hidden=!rows.hidden;this.setAttribute('aria-expanded',String(!rows.hidden))">
{label} <span>{len(items)}</span></button></th></tr></tbody><tbody id="{target}"{hidden}>"""
        tbl2 += "".join(rw for _, rw in sorted(items, key=lambda item: item[0])) + "</tbody>"
    html = html[:t0] + tbl2 + html[t1:]
    # governor cards -> readable blocks
    cards = re.findall(r"<div class='card'>(.*?)</div>", gov_block, re.S)
    # A time without a date must not become "today" on every rebuild.
    gts = ""
    notes = pathlib.Path(GOV) / "portfolio-notes.html"
    try:
        if gov_block and notes.read_text().strip() == gov_block.strip():
            timestamp = int(notes.stat().st_mtime)
            gts = f" <span class='ago-pri' data-ts='{timestamp}' data-pre='notes updated ' style='font-weight:400;text-transform:none;letter-spacing:0'></span>"
    except OSError:
        pass
    def first(t):
        m = re.match(r"(.+?[.!?])(\s+.*)?$", t.strip(), re.S)
        return (m.group(1), (m.group(2) or "").strip()) if m else (t, "")
    items = ""
    for qid, q, ctx, take in questions(rows, names):
        items += f"<li class='sg'><div class='t'>{_esc(q)}</div><div class='w'>{_esc(ctx)}</div><div class='s'><b>Suggest</b> {_esc(take)}</div></li>"
    for c in cards:
        m = re.match(r"\s*<b>(.*?)</b>\s*(.*)", c, re.S)
        t, b = (m.group(1).rstrip("."), m.group(2)) if m else ("", c)
        one, rest = first(b)
        more = f"<details><summary>More</summary>{rest}</details>" if rest else ""
        items += f"<li><div class='t'>{t}</div><div class='w'>{one}</div>{more}</li>"
    top = f"<h2>{heading}{gts}</h2><ul class='read2'>{items}</ul>"
    html = html.replace(s1.group(0), "<h2>Workstreams</h2>", 1)
    t1 = html.index("</table>", html.index("<h2>Workstreams</h2>")) + 8
    html = html[:t1] + top + html[t1:]
    html = re.sub(r"<h2>2\. ", "<h2>", html); html = re.sub(r"<h2>3\. ", "<h2>", html); html = re.sub(r"<h2>4\. ", "<h2>", html)
    return html
def env_id():
    return config().get("env", "")

def asset(name):
    with open(os.path.join(CODE, name)) as handle:
        return handle.read()

def redesigned(path, full):
    """The body for pages already on the new design, or None for the older generated page."""
    if path in ("/", "/portfolio.html", ""):
        return "Overview", lambda rows, mtime: ui.overview(GOV, rows, mtime)
    if path in ("/design", "/design.html"):
        return "Design", lambda rows, mtime: ui.design_page(GOV, rows, LOGO, mtime)
    if full:
        return None
    if path == "/schedule.html":
        return "Schedule", lambda rows, mtime: ui.schedule_page(GOV, rows, mtime)
    if path == "/report.html":
        return "Quota & pace", lambda rows, mtime: ui.quota_page(GOV, rows, mtime)
    if path == "/changelog.html":
        return "Changelog", lambda rows, mtime: ui.changelog_page(GOV, rows, mtime)
    match = re.fullmatch(r"/ws-([a-z0-9_-]+)\.html", path)
    if match and match[1] in stream_settings():
        title = stream_settings().get(match[1], {}).get("name", match[1])
        return title, lambda rows, mtime: ui.report(GOV, rows, match[1], mtime, env_id())
    return None

def wrap(html, path, mtime=None, full=False):
    stamp = page_version(path)
    new = None
    try:
        page = redesigned(path, full)
        if page:
            title, render = page
            new = render(snap_rows(), mtime or time.time())
            html = f"<!doctype html><html lang=en><head><meta charset=utf-8><meta name=viewport content='width=device-width,initial-scale=1'><title>{markup.escape(title)} · Portfolio</title></head><body>{new}</body></html>"
    except Exception as error:
        print("Redesigned page failed:", path, repr(error), flush=True)
        new = None
    match = re.fullmatch(r"/ws-([a-z0-9_-]+)\.html", path)
    if match and new is None:
        key = match[1]
        # An unmapped goal is different from a workstream without milestones.
        if "No milestones yet" in html and re.search(r"of [1-9]\d* milestones done", html):
            html = html.replace("No milestones yet", "No milestones linked")
            html = html.replace("Manager to define milestones.", "The report lists milestones below but has no matching link for this goal.")
        stream = stream_settings().get(key)
        row = snap_rows().get(key)
        if stream:
            title = markup.escape(stream["name"])
            html = re.sub(r"<h1>.*?</h1>", lambda _: f"<h1>{title}</h1>", html, count=1)
            html = re.sub(r"<title>.*?</title>", lambda _: f"<title>{title} · Portfolio</title>", html, count=1)
        if row and activity(row):
            policy = planned_group(stream or {})
            if policy:
                html = html.replace(f">{policy} · Report updated ", ">Report updated ", 1)
            status = "● " + activity(row) + (f" · {policy.lower()}" if policy else "")
            html = re.sub(r"<span class='chip' style='color:[^']+'>[^<]+</span>",
                          f"<span class='chip' style='color:#16a34a'>{status}</span>", html, count=1)
    if new is None:
        html = rehead(html, mtime or time.time())
        if path in ('/', '/portfolio.html', ''): html = reshape_overview(html)
        css = asset("shell.css") + asset("frame.css")
        classes = "mn"
    else:
        css = asset("frame.css") + asset("report.css")
        classes = "mn v2"
    js = """<script>(function(){var d=document.documentElement;if(navigator.userAgent.includes('Electron'))d.classList.add('electron');
var w=parseInt(localStorage.getItem('sbw')||'256',10);function set(v){w=Math.max(256,Math.min(420,v));d.style.setProperty('--sbw',w+'px');localStorage.setItem('sbw',w)}set(w);
if(localStorage.getItem('sbc')==='1')document.addEventListener('DOMContentLoaded',function(){document.body.classList.add('collapsed')});
document.addEventListener('DOMContentLoaded',function(){var r=document.createElement('div');r.className='rsz';r.title='Drag to resize, double-click to reset';document.body.appendChild(r);
r.addEventListener('mousedown',function(e){e.preventDefault();r.classList.add('drag');var mv=function(ev){set(ev.clientX)};var up=function(){r.classList.remove('drag');document.removeEventListener('mousemove',mv);document.removeEventListener('mouseup',up)};document.addEventListener('mousemove',mv);document.addEventListener('mouseup',up)});
r.addEventListener('dblclick',function(){set(256)});
function rel(t){var s=Math.max(0,Date.now()/1000-t);if(s<45)return 'just now';var m=Math.round(s/60);if(m<60)return m+' min ago';var h=Math.round(s/3600);if(h<24)return h+(h==1?' hour ago':' hours ago');var d=Math.round(s/86400);return d+(d==1?' day ago':' days ago')}
function tick(){document.querySelectorAll('.ago').forEach(function(e){e.textContent='Updated '+rel(+e.dataset.ts)});document.querySelectorAll('.ago-pri').forEach(function(e){e.textContent=(e.dataset.pre||'')+rel(+e.dataset.ts)})}
document.addEventListener('portfolio-updated',tick);tick();setInterval(tick,20000);
document.addEventListener('keydown',function(e){if((e.metaKey||e.ctrlKey)&&e.code==='Backslash'){e.preventDefault();var c=document.body.classList.toggle('collapsed');localStorage.setItem('sbc',c?'1':'0')}})})})()</script>"""
    html = html.replace("</head>", f"<style>{css}</style>{js}</head>", 1)
    html = html.replace("<body>", f"<body>{ui.sidebar(GOV, snap_rows(), path, LOGO, env_id())}<main class='{classes}' data-version='{stamp}'>", 1).replace("</body>", "</main></body>", 1)
    if path == "/report.html" and new is None:
        html = html.replace("href='/refresh'", "href='/refresh?pace=1'")
        html = html.replace("<a class='chip ago'", "<span class='chip'>Auto · 5 min</span><a class='chip ago'", 1)
    if path == "/changelog.html" and new is None:
        with open(os.path.join(CODE, "changelog.js")) as script:
            html = html.replace("</body>", "<script>window.initLog=function(){" + script.read() + "};initLog()</script></body>", 1)
    if path == "/changelog.html" and new is not None:
        chg_js = ("window.initChgFilters=function(active){var bar=document.querySelector('.filters'),list=document.getElementById('chg-list'),empty=document.getElementById('chg-empty');"
                  "if(!bar||!list)return;var btns=[...bar.querySelectorAll('button[data-f]')];"
                  "function apply(f){btns.forEach(function(b){b.setAttribute('aria-pressed',b.dataset.f===f?'true':'false')});"
                  "var shown=0;list.querySelectorAll('ul.chg').forEach(function(u){var uShown=0;u.querySelectorAll('li').forEach(function(li){"
                  "var v=li.dataset.v||'';var ok=f==='all'||v===f||(f==='trouble'&&(v==='Held'||v==='Stopped'));li.hidden=!ok;if(ok)uShown++});"
                  "u.hidden=uShown===0;var d=u.previousElementSibling;if(d&&d.classList.contains('day'))d.hidden=uShown===0;shown+=uShown});"
                  "if(empty)empty.hidden=shown>0}"
                  "btns.forEach(function(b){b.onclick=function(){apply(b.dataset.f)}});apply(active||'all')};initChgFilters();")
        html = html.replace("</body>", f"<script>{chg_js}</script></body>", 1)
    if path in ("/design", "/design.html") and new is not None:
        tok_js = ("window.fillDesignTokens=function(){var c=getComputedStyle(document.documentElement);"
                  "document.querySelectorAll('[data-tok]').forEach(function(e){e.textContent=c.getPropertyValue(e.dataset.tok).trim()})};"
                  "fillDesignTokens();document.addEventListener('portfolio-updated',fillDesignTokens);"
                  "try{matchMedia('(prefers-color-scheme:dark)').addEventListener('change',fillDesignTokens)}catch(e){}")
        html = html.replace("</body>", f"<script>{tok_js}</script></body>", 1)
    if match and new is not None and 'role="tablist"' in new:
        tabs_js = (
            "window.initWsTabs=function(activeTab,activeMs){"
            "var tabs=[...document.querySelectorAll('.ws-tabs [role=tab]')],panels=[...document.querySelectorAll('.tab-panel')];"
            "if(!tabs.length)return;"
            "function activate(id,pushHash){"
            "var target=tabs.find(function(t){return t.dataset.tab===id})||tabs[0];if(!target)return;var tid=target.dataset.tab;"
            "tabs.forEach(function(t){var on=t.dataset.tab===tid;t.setAttribute('aria-selected',on?'true':'false');t.tabIndex=on?0:-1});"
            "panels.forEach(function(p){p.hidden=p.dataset.panel!==tid});"
            "if(pushHash&&location.hash!=='#'+tid)history.replaceState(null,'','#'+tid)}"
            "tabs.forEach(function(t,i){t.onclick=function(){activate(t.dataset.tab,true)};"
            "t.onkeydown=function(e){"
            "if(e.key==='ArrowRight'){e.preventDefault();var n=tabs[(i+1)%tabs.length];activate(n.dataset.tab,true);n.focus()}"
            "else if(e.key==='ArrowLeft'){e.preventDefault();var p=tabs[(i-1+tabs.length)%tabs.length];activate(p.dataset.tab,true);p.focus()}"
            "else if(e.key==='Home'){e.preventDefault();activate(tabs[0].dataset.tab,true);tabs[0].focus()}"
            "else if(e.key==='End'){e.preventDefault();activate(tabs[tabs.length-1].dataset.tab,true);tabs[tabs.length-1].focus()}"
            "}});"
            "document.querySelectorAll('[data-jump-tab]').forEach(function(el){el.onclick=function(e){e.preventDefault();activate(el.dataset.jumpTab,true);window.scrollTo(0,0)}});"
            "var initial=activeTab||new URLSearchParams(location.search).get('tab')||location.hash.replace(/^#/,'');"
            "if(initial)activate(initial,false);"
            "var mBtns=[...document.querySelectorAll('[data-ms-filter]')],mRows=[...document.querySelectorAll('.ms-work>li')];"
            "function applyMs(f){mBtns.forEach(function(b){b.setAttribute('aria-pressed',b.dataset.msFilter===f?'true':'false')});"
            "mRows.forEach(function(r){var st=r.dataset.status;r.hidden=(f==='open'&&st==='done')||(f==='done'&&st!=='done')})}"
            "mBtns.forEach(function(b){b.onclick=function(){applyMs(b.dataset.msFilter)}});"
            "if(activeMs)applyMs(activeMs)};initWsTabs();"
        )
        html = html.replace("</body>", f"<script>{tabs_js}</script></body>", 1)
    with open(os.path.join(CODE, "live.js")) as script:
        html = html.replace("</body>", "<script>" + script.read() + "</script></body>", 1)
    return html
def pace_time():
    try: return os.path.getmtime(os.path.join(GOV, "report.html"))
    except FileNotFoundError: return 0

@maintenance.producer(ROOT)
def refresh_pace(force=False):
    with LOCK:
        if force or time.time() - pace_time() >= 300:
            subprocess.run([sys.executable, "report.py", "6"], **maintenance.child_options(), cwd=CODE, timeout=120, check=True)

def pace_loop():
    while True:
        try:
            refresh_pace()
        except (OSError, subprocess.SubprocessError) as exc:
            print("Pace refresh failed:", exc, flush=True)
        remaining = pace_time() + 300 - time.time()
        time.sleep(min(300, remaining) if remaining > 0 else 60)

def file_version(path):
    try: return os.stat(path).st_mtime_ns
    except FileNotFoundError: return 0

def page_version(path):
    name = os.path.basename(path) or "portfolio.html"
    data = pathlib.Path(DB).parent
    sources = [data / "views", data / "milestones", data / "facts", data / "examples", data / "briefs", data / "retrospectives"]
    parts = [sorted(pending_batches()), file_version(os.path.join(GOV, name)), file_version(DB), file_version(DB + "-wal"),
             [file_version(str(f)) for folder in sources for f in sorted(folder.glob("*.json"))],
             [file_version(os.path.join(CODE, f)) for f in ("ui.py", "blocks.py", "frame.css", "report.css")]]
    return hashlib.sha256(str(parts).encode()).hexdigest()[:20]

def inputs():
    # Watch source records separately from the snapshots written by regeneration.
    # A generated snapshot should update the view without triggering another build.
    files = [pathlib.Path(GOV) / name for name in (
        "portfolio.json", "prd.json", "cost.json", "budget.json", "decisions.md",
        "portfolio-notes.html", "report.html")]
    files.extend(sorted((pathlib.Path(DB).parent / "milestones").glob("*.json")))
    files.extend(sorted((pathlib.Path(DB).parent / "briefs").glob("*.json")))
    files.extend(sorted((pathlib.Path(DB).parent / "retrospectives").glob("*.json")))
    versions = tuple((str(p), file_version(p)) for p in files)
    with contextlib.closing(sqlite3.connect(f"file:{DB}?mode=ro", uri=True, timeout=1)) as db:
        actions = db.execute("select * from actions order by rowid").fetchall()
        settings = db.execute("select * from settings").fetchall()
    active = []
    try:
        with contextlib.closing(threads()) as db:
            active = db.execute("select thread_id,status,requested_at from orchestration_v2_projection_runs where status in ('running','starting','waiting') order by thread_id,requested_at").fetchall()
            # Include runs that both started and finished between checks.
            active.append(db.execute("select max(rowid) from orchestration_v2_projection_runs").fetchone())
    except sqlite3.Error:
        pass
    return versions, actions, settings, active

LAST_INPUTS = None
LAST_ATTEMPT = 0
FAILED = False
CHECK = threading.Lock()
@maintenance.producer(ROOT)
def regen(full=True):
    global LAST_INPUTS, LAST_ATTEMPT, FAILED
    with LOCK:
        LAST_ATTEMPT = time.monotonic()
        try:
            if full: subprocess.run([sys.executable, "report.py", "6"], **maintenance.child_options(), cwd=CODE, timeout=120, check=True)
            before = inputs() if os.path.exists(DB) else None
            subprocess.run([sys.executable, "portfolio.py"], **maintenance.child_options(), cwd=CODE, timeout=180, check=True)
            LAST_INPUTS = before
            FAILED = False
        except (OSError, sqlite3.Error, subprocess.SubprocessError) as error:
            FAILED = True
            print("Portfolio refresh failed:", error, flush=True)
            return False
    return True

def check_changes(path, manual):
    global LAST_INPUTS
    output = os.path.join(GOV, "report.html" if path == "/report.html" else "portfolio.html")
    if maintenance.paused(ROOT):
        return {"maintenance": True, "failed": manual, "version": page_version(path)}
    previous = file_version(output)
    if not CHECK.acquire(blocking=manual): return {"busy": True}
    try:
        if LOCK.locked() and not manual: return {"busy": True}
        if manual:
            # A concurrent request may already have rebuilt this report.
            if file_version(output) != previous:
                return {"version": page_version(path)}
            if path == "/report.html":
                refresh_pace(force=True)
            elif not regen(full=False):
                return {"failed": True}
        else:
            current = inputs()
            age = time.time() - file_version(os.path.join(GOV,"portfolio.html")) / 1e9
            changed = current != LAST_INPUTS
            # Debounce bursts of run starts without delaying source file edits.
            interval = 30 if FAILED else 3
            if (changed or age >= 600 or FAILED) and time.monotonic() - LAST_ATTEMPT >= interval:
                if not regen(full=False): return {"failed": True}
        return {"version": page_version(path), "failed": FAILED and path != "/report.html"}
    except (OSError, sqlite3.Error, subprocess.SubprocessError) as error:
        print("Update check failed:", error, flush=True)
        return {"failed": True}
    finally:
        CHECK.release()

def facts_loop():
    while True:
        try:
            done = subprocess.run([sys.executable, "facts.py"], cwd=CODE, timeout=420, capture_output=True, text=True)
            if done.returncode not in (0, 1):
                print("Figure check failed:", done.stderr[-600:], flush=True)
        except (OSError, subprocess.SubprocessError) as exc:
            print("Figure check failed:", exc, flush=True)
        time.sleep(300)

def report_loop():
    # The desktop window can be hidden or closed for hours. Keep source-backed
    # pages current independently, sharing the manual refresh lock.
    while True:
        check_changes("/", False)
        time.sleep(15)

class H(http.server.BaseHTTPRequestHandler):
    def log_message(self, *a): pass
    def send(self, code, body, ctype="text/html; charset=utf-8"):
        b = body if isinstance(body, bytes) else body.encode()
        self.send_response(code); self.send_header("Content-Type", ctype); self.send_header("Content-Length", str(len(b))); self.send_header("Cache-Control", "no-store"); self.end_headers(); self.wfile.write(b)
    def do_GET(self):
        p = urllib.parse.urlparse(self.path).path
        if p in ("/", ""): p = "/portfolio.html"
        if p.startswith("/open/"):
            # http link -> hand off to the Portfolio app (chat clients only linkify http)
            tgt = p[len("/open/"):].strip("/")
            if re.fullmatch(r"(ws/[a-z0-9-]+|)", tgt):
                subprocess.Popen(["open", "portfolio://" + tgt])
                self.send(200, "<!doctype html><meta charset=utf-8><title>Opening Portfolio</title><body style='font:15px -apple-system,sans-serif;background:#16171a;color:#cfd2d8;padding:40px'>Opening in the Portfolio app… <script>setTimeout(()=>window.close(),600)</script>")
            else: self.send(404, "not found")
            return
        if p == "/api/pace-time":
            self.send(200, json.dumps({"updated": pace_time()}), "application/json"); return
        if p == "/icon.png":
            for cand in (os.path.join(os.path.dirname(CODE), "portfolio-app", "icon.png"),
                         os.path.join(CODE, "icon.png")):
                if os.path.exists(cand):
                    with open(cand, "rb") as f:
                        self.send(200, f.read(), "image/png"); return
            self.send(404, "not found"); return
        if p in ("/design", "/design.html"):
            self.send(200, wrap("", "/design", time.time(), False)); return
        if p in ("/api/changes", "/refresh"):
            query = urllib.parse.parse_qs(urllib.parse.urlparse(self.path).query)
            page = query.get("page", [urllib.parse.urlparse(self.headers.get("Referer", "")).path])[0]
            if query.get("pace") == ["1"]: page = "/report.html"
            if not re.fullmatch(r"/(?:design(?:\.html)?|(?:portfolio|changelog|schedule|report|ws-[a-z0-9_-]+)\.html)?", page):
                page = "/"
            status = check_changes(page, p == "/refresh" or query.get("refresh") == ["1"])
            if p == "/api/changes":
                self.send(200, json.dumps(status), "application/json")
            else:
                self.send_response(303); self.send_header("Location", page)
                self.send_header("Content-Length", "0"); self.end_headers()
            return
        if p == "/api/snapshot":
            c = sqlite3.connect(f"file:{DB}?mode=ro", uri=True); c.row_factory = sqlite3.Row
            last = c.execute("select max(ts) from snapshots").fetchone()[0]
            streams = stream_settings()
            rows = []
            pending = pending_batches()
            for r in c.execute("select * from snapshots where ts=? order by priority", (last,)):
                if r["ws"] not in streams: continue
                stream = streams[r["ws"]]
                r = dict(r, batch_pending=r["ws"] in pending)
                rows.append(dict(r, label=stream["name"], group=overview_group(stream, r),
                                 policy=planned_group(stream)))
            ms = [dict(r) for r in c.execute("select * from milestones")]
            self.send(200, json.dumps({"ts": last, "workstreams": rows, "milestones": ms}), "application/json"); return
        name = os.path.basename(p)
        if name in ("portfolio.html", "report.html", "changelog.html", "schedule.html") or (name.startswith("ws-") and name.endswith(".html")):
            full = urllib.parse.parse_qs(urllib.parse.urlparse(self.path).query).get("full") == ["1"]
            fn = f"{GOV}/{name}"
            if os.path.exists(fn):
                with open(fn, errors="ignore") as page:
                    content = page.read()
                    modified = os.fstat(page.fileno()).st_mtime
                if "</body>" not in content:
                    self.send(503, "Page being written"); return
                self.send(200, wrap(content, p, modified, full)); return
            if name == "schedule.html" and not full:
                self.send(200, wrap("", p, time.time(), False)); return
        self.send(404, "not found")
class S(socketserver.ThreadingMixIn, http.server.HTTPServer): daemon_threads = True; allow_reuse_address = True
if __name__ == "__main__":
    server = S(("127.0.0.1", int(os.environ.get("PORTFOLIO_PORT", "8765"))), H)
    try:
        regen()
    except maintenance.Paused:
        pass  # Serve the last complete reports during maintenance.
    threading.Thread(target=report_loop, daemon=True).start()
    threading.Thread(target=pace_loop, daemon=True).start()
    threading.Thread(target=facts_loop, daemon=True).start()
    server.serve_forever()
