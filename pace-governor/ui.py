"""Portfolio app display layer: sidebar, Overview and workstream reports built from live data.
Read-only. server.py calls sidebar(), overview() and report(); nothing here writes a file.
Sources: portfolio.json, portfolio.db (snapshots passed in, actions), milestones/<id>.json,
views/<id>.json (plain-language display data, owned by each workstream manager), report.html (quota)."""
import datetime as dt
import html
import json
import os
import re
import sqlite3
import time
from zoneinfo import ZoneInfo

import blocks as report_blocks

HOME = os.path.expanduser("~")
DATA = os.environ.get("PORTFOLIO_DATA") or os.environ.get("PORTFOLIO_HOME") or f"{HOME}/.portfolio"
PT = ZoneInfo("America/Los_Angeles")
MANAGER = os.environ.get("PORTFOLIO_MANAGER", "")

def E(value):
    return html.escape(str(value))

def rich(value):
    """Escape, then allow **bold** in display data."""
    return re.sub(r"\*\*(.+?)\*\*", r"<b>\1</b>", E(value))

def read_json(path):
    try:
        with open(path) as handle:
            data = json.load(handle)
        return data if isinstance(data, dict) else {}
    except (OSError, ValueError):
        return {}

def settings(gov):
    data = read_json(os.path.join(gov, "portfolio.json"))
    if data:
        return data
    try:
        import storage
        return storage.config()
    except Exception:
        return {}

def milestones(ws):
    return read_json(f"{DATA}/milestones/{ws}.json")

def view(ws):
    return read_json(f"{DATA}/views/{ws}.json")

def brief(ws):
    return read_json(f"{DATA}/briefs/{ws}.json")

def retrospective(ws):
    return read_json(f"{DATA}/retrospectives/{ws}.json")

def facts(ws):
    return read_json(f"{DATA}/facts/{ws}.json").get("facts") or {}

def problems(ws=None):
    found = read_json(f"{DATA}/facts/checks.json").get("problems") or []
    return found if ws is None else [p for p in found if p["ws"] == ws]

def number(value):
    if isinstance(value, float) and not value.is_integer():
        return f"{value:,.2f}"
    if isinstance(value, (int, float)):
        return f"{int(value):,}"
    return str(value)

def fill(text, figures):
    """Put collected figures into {name} places. A missing figure shows as '?', never as a guess."""
    return re.sub(r"\{([\w.]+)\}", lambda m: number(figures[m[1]]["value"]) if m[1] in figures else "?", str(text))

def stamp(text):
    """'2026-12-23 1:47 PM PT' or ISO with offset, shown as 'Wed 23 Dec, 1:47 PM PT'."""
    text = str(text or "").strip()
    try:
        when = dt.datetime.strptime(text.replace(" PT", ""), "%Y-%m-%d %I:%M %p").replace(tzinfo=PT)
    except ValueError:
        try:
            when = dt.datetime.fromisoformat(text.replace("Z", "+00:00"))
        except ValueError:
            return text
        if not when.tzinfo:
            return text
    return when.astimezone(PT).strftime("%a %-d %b, %-I:%M %p PT")

# ---------------------------------------------------------------- workstreams

SAY = {"working": "Working", "idle": "Idle", "paused": "Paused", "closed": "Closed"}
GLYPH = {
    "working": '<circle cx="6" cy="6" r="4.5" fill="var(--live)"/>',
    "idle": '<circle cx="6" cy="6" r="4" fill="none" stroke="var(--ink3)" stroke-width="1.5"/>',
    "paused": '<path d="M4 2.5v7M8 2.5v7" stroke="var(--ink3)" stroke-width="1.8"/>',
    "closed": '<path d="M2.5 6.3l2.4 2.4 4.6-5" fill="none" stroke="var(--ink3)" stroke-width="1.6"/>',
}

def glyph(state):
    return f'<svg class="g" viewBox="0 0 12 12" role="img" aria-label="{SAY[state]}">{GLYPH[state]}</svg>'

def is_working(row):
    return bool(row and (row.get("running") or row.get("batch_pending")))

def health(ws):
    judged = dict(view(ws).get("health") or {})
    if judged:
        figures = facts(ws)
        judged["reason"] = fill(judged.get("reason", ""), figures)
        judged["review"] = any((figures.get(k) or {}).get("value") != v for k, v in (judged.get("basedOn") or {}).items())
    return judged

def workstreams(gov, rows):
    out = []
    for w in settings(gov).get("workstreams", []):
        ws, row = w["id"], rows.get(w["id"])
        if is_working(row):
            state = "working"
        elif w.get("closed"):
            state = "closed"
        elif w.get("paused") or w.get("pending") or w.get("snoozedUntil"):
            state = "paused"
        else:
            state = "idle"
        items = milestones(ws).get("milestones") or []
        out.append({
            "id": ws, "name": w["name"], "priority": w.get("priority", 99), "state": state,
            "line": fill(view(ws).get("line") or w.get("brief") or "", facts(ws)), "settings": w, "items": items,
            "done": sum(1 for m in items if m.get("status") == "done"), "total": len(items),
            "health": health(ws) if state != "closed" else {},
        })
    return sorted(out, key=lambda x: (x["priority"], x["name"]))

def split(streams):
    """Working and idle first; paused, closed and the miscellaneous row folded."""
    active = [w for w in streams if w["state"] == "working" or (w["state"] == "idle" and w["id"] != "other")]
    return active, [w for w in streams if w not in active]

def href(ws):
    return f"/ws-{ws}.html"

# ---------------------------------------------------------------- asks

def _words(text):
    return set(re.findall(r"[a-z0-9]+", re.sub(r"\([^)]*\)", "", text.lower())))

def asks(gov, streams):
    """Every needsYou line, merged when one says the same thing as another."""
    found = []
    for w in streams:
        if not (w["state"] == "closed" and retrospective(w["id"])):
            ex = milestones(w["id"]).get("exec") or {}
            for source in (ex or w["settings"].get("exec") or {},):
                for text in source.get("needsYou") or []:
                    found.append({"text": str(text).strip(), "ws": w["id"], "name": w["name"], "asof": source.get("asOf", "")})
        for a in view(w["id"]).get("asks") or []:   # an ask written for the page, with its consequence
            say = lambda key: fill(a.get(key) or "", facts(w["id"]))
            found.append({"text": say("text"), "detail": say("detail"), "note": say("note"), "ws": w["id"], "name": w["name"], "asof": a.get("asOf", "")})
    # The portfolio manager repeats other streams' asks: let the owning stream claim them first.
    found.sort(key=lambda a: (a["ws"] == "ops", -len(a["text"])))
    merged = []
    for ask in found:
        words = _words(ask["text"])
        for kept in merged:
            seen = _words(kept["text"])
            if words and seen and len(words & seen) / min(len(words), len(seen)) >= 0.8:
                break
        else:
            merged.append(ask)
    return merged

def ask_list(items, with_source=True):
    count = f' <span class="count">{len(items)}</span>' if items else ""
    body = []
    for a in items:
        if a.get("detail"):
            link = f'<a href="{href(a["ws"])}">{E(a["name"])}</a>, as of {E(stamp(a["asof"]))}. ' if with_source else ""
            body.append(f'<li class="stack"><b>{E(a["text"])}</b><span class="s">{E(a["detail"])}</span><span class="m">{link}{E(a.get("note", ""))}</span></li>')
            continue
        parts = re.split(r"(?<=[a-z0-9)])\. (?=[A-Z])", a["text"], 1)
        match = re.match(r"(.*?)\s*\((.*)\)\.?\s*$", parts[0])
        if len(parts) == 2:
            title, detail = parts
        else:
            title, detail = (match[1], match[2]) if match else (a["text"], "")
        title = title.rstrip(".")
        source = f'<a href="{href(a["ws"])}">{E(a["name"])}</a>' if with_source else E(a["name"])
        asof = f", as of {E(stamp(a['asof']))}" if a["asof"] else ""
        wide = "" if detail else ' class="wide"'
        detail = f'<span class="s">{E(detail[:1].upper() + detail[1:])}</span>' if detail else ""
        body.append(f'<li{wide}><b>{E(title)}</b>{detail}<span class="m">{source}{asof}</span></li>')
    inner = f'<ul class="ask-list">{"".join(body)}</ul>' if body else '<p class="none">Nothing needed.</p>'
    return f"<section><h2>Needs you{count}</h2>{inner}</section>"

# ---------------------------------------------------------------- changes

ROUTINE = re.compile(r"no (new )?(placement )?change|compliance wake|burn[- ](spike )?wake|watcher wake|refreshed status", re.I)
VERBS = (
    ("Shipped", r"^(published|landed|shipped|deployed)\b|\bpublished .*live|\blive at\b"),
    ("Held", r"^(held|holding)\b|\bheld\b.*audit"),
    ("Stopped", r"^(paused|stopped|closed|refused)\b|\brefused by\b"),
    ("Fixed", r"^(fixed|removed|added a .* guard)\b"),
    ("Asked", r"^asked\b"),
    ("Started", r"^(started|woke|restarted|launched|resumed)\b|\brestarting\b"),
    ("Moved", r"^(moved|move)\b"),
)

def verb(summary, by):
    for label, pattern in VERBS:
        if re.search(pattern, summary, re.I):
            return label
    return "Decided" if by == "owner" else "Noted"

def changes(ws=None, since=0, limit=60):
    query = "select ts, summary, ws, by from actions where ts >= ?" + (" and ws = ?" if ws else "") + f" order by ts desc limit {int(limit)}"
    try:
        db = sqlite3.connect(f"file:{DATA}/portfolio.db?mode=ro", uri=True, timeout=1)
        try:
            rows = db.execute(query, (since, ws) if ws else (since,)).fetchall()
        finally:
            db.close()
    except sqlite3.Error:
        return []
    return [{"ts": ts, "text": summary or "", "ws": w, "verb": verb(summary or "", by)}
            for ts, summary, w, by in rows if not ROUTINE.search(summary or "")]

def short(text, limit=130):
    first = re.split(r"(?<=[a-z0-9)\]])\. (?=[A-Z])", text.strip(), 1)[0].rstrip(".")
    return first if len(first) <= limit else first[:limit].rsplit(" ", 1)[0] + "…"

def change_list(items, names, show_ws=True, days=True):
    if not items:
        return '<p class="none">Nothing recorded in this window.</p>'
    out, day = [], None
    for c in items:
        when = dt.datetime.fromtimestamp(c["ts"], PT)
        label = when.strftime("%a %-d %b")
        if label != day:
            if day:
                out.append("</ul>")
            out.append((f'<p class="day">{label}</p>' if days else "") + '<ul class="rows chg' + ("" if show_ws else " nows") + '">')
            day = label
        link = ""
        if show_ws:
            name = names.get(c["ws"])
            link = f'<a class="m w" href="{href(c["ws"])}">{E(name)}</a>' if name else '<span class="m w"></span>'
        out.append(f'<li data-v="{E(c["verb"])}"><time class="m nw">{when.strftime("%-I:%M %p")}</time><span class="v">{c["verb"]}</span>'
                   f'<span class="x" title="{E(c["text"])}">{E(short(c["text"]))}</span>{link}</li>')
    return "".join(out) + "</ul>"

# ---------------------------------------------------------------- quota

def quota(gov):
    """The table report.py already writes. Returns [] if its shape changes."""
    try:
        with open(os.path.join(gov, "report.html")) as handle:
            page = handle.read()
    except OSError:
        return []
    table = re.search(r"<h2>1\. Are we on budget\?</h2>\s*<table>(.*?)</table>", page, re.S)
    out = []
    for row in re.findall(r"<tr><td><b>.*?</tr>", table[1] if table else "", re.S):
        name = re.search(r"<b>(.*?)</b>", row)
        left = re.search(r"Share of the weekly quota still unused'>(\d+)%", row)
        reset = re.search(r"title='Quota resets ([^']*)'>([^<]*)<", row)
        mult = re.search(r"Burn now divided by budget\. 1\.0x = exactly on budget'>([\d.]+)×<", row)
        badge = re.search(r"<span class='badge (\w+)'>(.*?)</span><div class='dim'>(.*?)</div>", row, re.S)
        if not (name and left and reset):
            continue
        span = re.match(r"(?:(\d+)d )?(\d+)h", reset[2])
        hours = int(span[1] or 0) * 24 + int(span[2]) if span else None
        out.append({"name": name[1], "left": int(left[1]), "reset": reset[2], "resetAt": reset[1], "hours": hours,
                    "mult": float(mult[1]) if mult else 0.0, "badgeClass": badge[1] if badge else "",
                    "risk": badge[2] if badge else "", "detail": re.sub(r"<br>", " · ", badge[3]) if badge else ""})
    return out

def quota_list(rows):
    if not rows:
        return '<p class="none">No quota reading. <a href="/report.html">Open the pace report</a>.</p>'
    out = []
    for q in rows:
        week = min(100, q["hours"] / 1.68) if q["hours"] is not None else None
        mark = f'<u style="left:{week:.0f}%"></u>' if week is not None else ""
        label = f'{q["left"]}% of quota left' + (f", {week:.0f}% of the week left" if week is not None else "")
        risk = ""
        if q["risk"] == "High risk":
            risk = f' <span class="off">▲ {E(q["detail"])}</span>'
        elif q["risk"] == "Unknown":
            risk = f' <span class="m">{E(q["detail"])}</span>'
        out.append(f'<li><b>{q["name"]}</b><span class="tr" role="img" aria-label="{label}"><i style="width:{q["left"]}%"></i>{mark}</span>'
                   f'<span class="s">{q["left"]}% left, resets in {E(q["reset"])}{risk}</span></li>')
    key = ('<p class="m key-note"><span class="sw done"></span>quota left &nbsp; <span class="sw mark"></span>share of the week left. '
           'A bar that stops short of its mark has been used faster than even pace.</p>')
    return f'<ul class="rows q">{"".join(out)}</ul>{key}'

def effort(gov):
    """7-day agent run-hours per workstream from schedule.html."""
    try:
        with open(os.path.join(gov, "schedule.html")) as handle:
            page = handle.read()
    except OSError:
        return []
    found = [(html.unescape(name).strip(), int(hours))
             for name, hours in re.findall(r"<title>([^<:]+): (\d+) h in 7 days</title>", page) if int(hours) > 0]
    found.sort(key=lambda item: (-item[1], item[0]))
    return found

def _parse_short_pt(text):
    """Parse 'Sun 27 Dec 10:00 PM PT' or 'YYYY-MM-DD h:mm AM PT' into a PT datetime, or None."""
    text = str(text or "").strip().replace(" PT", "")
    now_dt = dt.datetime.now(PT)
    try:
        return dt.datetime.strptime(text, "%Y-%m-%d %I:%M %p").replace(tzinfo=PT)
    except ValueError:
        pass
    cleaned = re.sub(r"^[A-Z][a-z]{2}\s+", "", text)
    for year in (now_dt.year, now_dt.year + 1):
        try:
            parsed = dt.datetime.strptime(f"{year} {cleaned}", "%Y %d %b %I:%M %p").replace(tzinfo=PT)
            if year == now_dt.year and (now_dt - parsed).days > 180:
                continue
            return parsed
        except ValueError:
            continue
    return None

def quota_page(gov, rows, mtime):
    q = quota(gov)
    high = [x for x in q if x["risk"] == "High risk"]
    unknown = [x for x in q if x["risk"] == "Unknown"]
    if high:
        lead = (" and ".join(f'<b>{E(x["name"])}</b>' for x in high)
                + (" is" if len(high) == 1 else " are") + " on pace to run out before reset.")
        sub = " · ".join(f'{E(x["name"])}: {x["mult"]:.1f}× budget ({E(x["detail"])})' for x in high)
    elif q:
        lead = "All metered quotas are inside their budgets."
        sub = ("Stale reading on " + ", ".join(E(x["name"]) for x in unknown) + "." if unknown
               else "Estimate from the last hour of use against even-pace budget.")
    else:
        lead = "No quota readings available."
        sub = ""
    sub_html = f'<p class="s">{sub}</p>' if sub else ""

    scale = max(2.5, max((x["mult"] for x in q), default=0.0) * 1.15)
    mark_pct = 100.0 / scale
    burn_rows = []
    for x in q:
        over = x["mult"] > 1.0 or x["risk"] == "High risk"
        w_pct = min(100.0, x["mult"] / scale * 100.0)
        flag = ' <span class="off">▲ over</span>' if over else ""
        bar_el = (f'<i style="width:{w_pct:.1f}%{";background:var(--over)" if over else ""}"></i>'
                  if x["mult"] > 0 else "")
        burn_rows.append(
            f'<li><span>{E(x["name"])}{flag}</span><span class="tr">{bar_el}'
            f'<s class="bmark" style="left:{mark_pct:.1f}%"></s></span><span>{x["mult"]:.1f}×</span></li>')
    burn_html = (f'<ul class="rows hb">{"".join(burn_rows)}</ul><p class="m key-note">Dashed line: budget, 1.0×</p>'
                 if burn_rows else '<p class="none">No burn data.</p>')

    eff = effort(gov)
    if eff:
        peak = max(h for _, h in eff) or 1
        eff_rows = "".join(f'<li><span>{E(name)}</span><span><i style="width:{hours / peak * 100:.1f}%"></i></span><span>{hours} h</span></li>'
                           for name, hours in eff)
        eff_html = (f'<ul class="rows hb">{eff_rows}</ul>'
                    '<p class="m key-note">Hours an agent thread was running, waiting included. A sign of effort, not of cost or progress.</p>')
    else:
        eff_html = '<p class="none">No 7-day effort data.</p>'

    right = refresh_chip(mtime).replace("href='/refresh'", "href='/refresh?pace=1'")
    status = '<span class="m nw pace-note">Auto · 5 min</span>'
    body = (f'<div><p class="lead">{lead}</p>{sub_html}</div>'
            f'<section><h2>Will each quota last the week?</h2>{quota_list(q)}</section>'
            f'<section><h2>Burn against budget <span class="m">1.0 = exactly even pace</span></h2>{burn_html}</section>'
            f'<section><h2>Where the effort went <span class="m">agent hours, last 7 days</span></h2>{eff_html}</section>'
            '<p class="m"><a class="act" href="/report.html?full=1">Full pace report: 6-hour sparklines and thread breakdown</a></p>')
    return head("Quota & pace", status, right) + f'<div class="page">{body}</div>'

def schedule_page(gov, rows, mtime):
    streams = workstreams(gov, rows)
    q = quota(gov)
    now_dt = dt.datetime.now(PT)
    horizon = now_dt + dt.timedelta(days=7)
    events = []
    sized_open = []
    unsized_open = []

    for w in streams:
        if w["state"] == "closed":
            continue
        sn = w["settings"].get("snoozedUntil")
        if sn:
            when = _parse_short_pt(sn)
            if when and now_dt <= when <= horizon:
                events.append((when, f'{w["name"]} comes off snooze', w["id"]))
        elif w["settings"].get("paused"):
            m = re.search(r"resumes ([A-Z][a-z]{2} \d{1,2} [A-Z][a-z]{2} \d{1,2}:\d{2} [AP]M PT)", w["settings"].get("brief", ""))
            if m:
                when = _parse_short_pt(m[1])
                if when and now_dt <= when <= horizon:
                    events.append((when, f'{w["name"]} resumes', w["id"]))
        open_ms = [m for m in w["items"] if m.get("status") != "done"]
        if not open_ms:
            continue
        sized = [m for m in open_ms if m.get("estHoursLeft") is not None]
        if len(sized) == len(open_ms) and w["state"] != "paused":
            hrs = sum(float(m["estHoursLeft"]) for m in open_ms)
            finish_dt = now_dt + dt.timedelta(hours=hrs)
            sized_open.append((w, hrs, finish_dt))
            if finish_dt <= horizon:
                events.append((finish_dt, f'{w["name"]} estimated finish (~{hrs:g} h left)', w["id"]))
        else:
            unsized_open.append((w, open_ms, sized))

    for x in q:
        when = _parse_short_pt(x.get("resetAt"))
        if when and now_dt <= when <= horizon:
            events.append((when, f'{x["name"]} quota resets', None))

    events.sort(key=lambda e: (e[0], e[1]))
    if sized_open:
        lead = f'{len(sized_open)} open workstream{" has" if len(sized_open) == 1 else "s have"} a finish estimate.'
    else:
        lead = "No open workstream has a finish date yet."
    ws_events = [e for e in events if e[2]]
    if ws_events:
        first_when, first_label, _ = ws_events[0]
        lead += f' Next up: <b>{E(first_label)}</b> ({E(first_when.strftime("%a %-d %b, %-I:%M %p"))}).'

    ev_html, day = [], None
    for when, label, ws_id in events:
        dlabel = when.strftime("%a %-d %b")
        if dlabel != day:
            if day:
                ev_html.append("</ul>")
            ev_html.append(f'<p class="day">{dlabel}</p><ul class="rows sched">')
            day = dlabel
        text = f'<a href="{href(ws_id)}">{E(label)}</a>' if ws_id else E(label)
        ev_html.append(f'<li><time class="m nw">{when.strftime("%-I:%M %p")}</time><span>{text}</span></li>')
    dated = ("".join(ev_html) + "</ul>") if ev_html else '<p class="none">Nothing dated in the next 7 days.</p>'

    need_rows = []
    for w, open_ms, sized in unsized_open:
        if sized:
            hrs = sum(float(m["estHoursLeft"]) for m in sized)
            note = f'{len(sized)} of {len(open_ms)} open milestones sized: {hrs:g} h for those'
        else:
            note = f'{len(open_ms)} open milestone{"s" if len(open_ms) != 1 else ""}, no usable estimate'
        need_rows.append(
            f'<li><span class="n">{w["priority"]}</span>{glyph(w["state"])}<a href="{href(w["id"])}">{E(w["name"])}</a>'
            f'<span class="s l">{E(note)}</span>{mini(w)}</li>')
    sizing = f'<ul class="rows ws">{"".join(need_rows)}</ul>' if need_rows else '<p class="none">Every open workstream with milestones is sized.</p>'

    body = (f'<div><p class="lead">{lead}</p><p class="s">A finish date appears here once every open milestone in a workstream has an estimate.</p></div>'
            f'<section><h2>What has a date <span class="m">next 7 days, PT</span></h2>{dated}</section>'
            f'<section><h2>What needs sizing before it can have one</h2>{sizing}</section>'
            '<p class="m"><a class="act" href="/schedule.html?full=1">Full schedule projection and 7-day effort chart</a></p>')
    return head("Schedule", "", refresh_chip(mtime)) + f'<div class="page">{body}</div>'

def changelog_page(gov, rows, mtime):
    streams = workstreams(gov, rows)
    names = {w["id"]: w["name"] for w in streams}
    items = changes(limit=250)
    buttons = "".join(
        f'<button type="button" data-f="{key}" aria-pressed="{"true" if key == "all" else "false"}">{label}</button>'
        for key, label in (("all", "Everything"), ("Shipped", "Shipped"), ("trouble", "Held or stopped"), ("Decided", "Decisions")))
    body = (f'<section><div class="filters" role="group" aria-label="Filter changes">{buttons}</div>'
            f'<div id="chg-list">{change_list(items, names, show_ws=True, days=True)}</div>'
            '<p class="none" id="chg-empty" hidden>No matching changes.</p>'
            '<p class="m key-note">Outcomes only. Routine checks by the manager (“tick, no change”) stay in its own log.</p></section>'
            '<p class="m"><a class="act" href="/changelog.html?full=1">Full legacy activity log</a></p>')
    return head("Changelog", "", refresh_chip(mtime)) + f'<div class="page">{body}</div>'

DESIGN_TOKENS = (
    ("--ink", "Ink", "Text, and work that is done."),
    ("--live", "Indigo", "What is moving or new, what you can click, and the one series to watch in a chart."),
    ("--over", "Red", "Over a limit. Always with the number."),
    ("--warn", "Amber", "The words “At risk”. Text only."),
    ("--track", "Track", "What is not done yet."),
    ("--bg", "Paper", "The page. Warm off-white, not blue-grey."),
    ("--side", "Side", "Navigation, one step back from the page."),
    ("--line", "Hairline", "The only divider."),
)

DESIGN_TYPE = (
    ("--t-title", "Page title, once", 600),
    ("--t-lead", "The lead sentence and key figures", 400),
    ("--t-body", "Body and section heads", 400),
    ("--t-small", "Supporting text and navigation", 400),
    ("--t-meta", "Times, units and keys", 400),
    ("--t-min", "Smallest allowed, also in charts", 400),
)

DESIGN_PREFS = (
    ("Order every page by the owner’s questions",
     "Where we are in one sentence, what needs you, what is left, what changed.",
     "Previously the Overview opened with a table of agents and models, and asks sat in day-old notes below it. You can unblock work in seconds; that comes first.",
     "Not: a page ordered by what the system can count."),
    ("Keep one queue of asks, and list each ask once",
     "One verb, one source, one age. Asks that wait on a paused workstream fold away.",
     "Repeated asks make a short list look long, and stale ones teach you to ignore it.",
     "Not: “waiting on you” notes scattered in each report’s prose."),
    ("“Working” means work is moving anywhere",
     "An outside batch counts, not only our own agents.",
     "Calling a stream idle while hundreds of trials are being read externally breaks trust in the state indicator.",
     "Not: state = number of running threads."),
    ("State is a shape. Health is a word. Healthy is silent",
     "Four shapes for state. “At risk” or “Off track” appears only when true, always with the reason.",
     "If everything wears a green badge, the one amber badge has to shout. Silence makes the exception visible.",
     "Not: “On track” pills on every row."),
    ("Order workstreams by your priority, and never re-sort them",
     "The sidebar and the Overview use the same order. Only paused and closed work folds away.",
     "You learn where things are. A list that reshuffles when an agent starts breaks that memory, and hides low-priority work running ahead of top priorities.",
     "Not: groups named Running, Idle, Paused, Snoozed, Closed."),
    ("Measured is solid, estimated is dotted, unknown is a sentence",
     "“Finish date not known” is a complete answer.",
     "Placeholder bars and partial totals pretend an estimate exists when most milestones are unsized.",
     "Not: placeholder bars, or a total made from the parts that happen to have numbers."),
    ("Show outcomes, not activity",
     "Agent hours live in Quota & pace. Commit counts, model lists and report scores are gone.",
     "Hours say what was spent, not what was achieved. On the Overview they read as progress.",
     "Not: “17 agent-h this week · L4 · 0 shipped per day”."),
    ("Same frame everywhere, up to four charts of its own",
     "Every report has the same shared sections. Between them, a workstream may add up to four visuals that answer its own questions.",
     "You learn the page once. An empty section says “Nothing needed”, so silence is never ambiguous.",
     "Not: a custom page per workstream, or one generic page that fits none."),
    ("Draw the limit, and draw what is stuck",
     "A rate without its limit is trivia. The held value sits beside the improving ones.",
     "A chart that shows only the line that improved misleads by being tidy when another subset is still over the limit.",
     "Not: only the line that improved."),
    ("Hairlines and space, not boxes",
     "A raised surface is for an ask or an example. Nothing else gets a card.",
     "Cards inside sections inside cards spend width on borders and make every item equally loud.",
     "Not: pills, gauges, donuts, gradients, shadows or emoji icons."),
)

# What goes into a good report. Frozen examples can be placed under $PORTFOLIO_DATA/examples/<ws>.json.

REPORT_PARTS = (
    ("The finding", "One sentence, at most 40 words. Say what a progress bar would hide, not how busy the work was.",
     "The reader shows 80 option pairs without saying they were never compared directly.", "Finished. 7 of 7 milestones done."),
    ("What needs you", "Only what you alone can decide. Say what changes with a yes, who proposed it and what nobody has checked.",
     "Show the 80 comparison notes in the reader? Ranking does not change. Cost and time not estimated.", "Please review the notes."),
    ("One real case, drawn", "One picture that belongs to this work alone. Start with a case you can follow, then the totals.",
     "Two options against the same baseline, with the missing direct comparison left open.", "A gauge, a donut, or a row of number tiles."),
    ("The numbers behind it", "Each with its whole, its limit and its time.",
     "33 of 100 rows wrong, limit 2%.", "33% error rate."),
    ("What is left", "Open work in plain words. If the finish date is not known, say so.",
     "Close 3 reopened gaps.", "TASK-4 in progress, 10 unsized."),
    ("What changed", "The last three outcomes, one verb each. Older ones fold away.",
     "8:34 AM, Shipped: 189 more notes went live.", "Worker restarted; no change."),
    ("Risks", "Who checked it, and what is still unknown.",
     "No human reviewer has read the newest batch. One model both wrote and checked them.", "Quality risk: medium."),
    ("Under a toggle", "How it was counted, source quotes, finished work, and where each figure comes from.",
     "How these were counted", "A method paragraph above the finding."),
)

REPORT_SHAPES = (
    ("How many are through?", "One bar for the whole, with a key"),
    ("Are we inside the limit?", "Rates on one scale, with the limit drawn"),
    ("How far can I trust it, and where does it break?", "Three real cases on one line of steps, cut where they stop"),
    ("These two look rankable. Are they?", "A shared baseline, two results, and the missing side left open"),
)

REPORT_CAUGHT = (
    ("Show all 750 notes", "Show 80", "Run the product before you ask to change it. Most other cases were already covered."),
    ("86 pairs matched by a script", "80, after reading all 86", "A script match is a lead. Read them all, or say how many you read."),
    ("0.79 beats 0.84", "0.79 is not proven better", "Claim no more than the evidence supports."),
    ("A full bar for “22 of 22 drafts written”", "The share that can be relied on", "Solid means one thing on a page: you may rely on it."),
    ("A thin sliver for no progress", "Nothing drawn", "Zero looks like zero."),
)

REPORT_CHECKS = (
    "You can say the finding, the ask and what is left after one minute.",
    "The page shows at most 450 words before anything is opened.",
    "Every number comes from a script, or is marked as typed, with its time and source. Recount last: live work moves while you design.",
    "Unknowns are written out: not measured, not estimated, not checked.",
    "It says who checked: a script, an AI model or a person.",
    "At 390 px nothing scrolls sideways, and no text is under 11 px. Light, dark and every toggle opened.",
    "Use consistent local times. No milestone codes, commit ids or thread names.",
)

def report_guide():
    parts = "".join(f'<li><span class="n">{i}</span><div><b>{E(t)}</b><p class="s">{E(rule)}</p></div>'
                    f'<div class="s"><p class="yes">{E(good)}</p><p class="no"><b>Not:</b> {E(bad)}</p></div></li>'
                    for i, (t, rule, good, bad) in enumerate(REPORT_PARTS, 1))
    shapes = "".join(f"<tr><td>{E(q)}</td><td>{E(draw)}</td></tr>" for q, draw in REPORT_SHAPES)
    caught = "".join(f"<tr><td>{E(a)}</td><td><b>{E(b)}</b></td><td>{E(c)}</td></tr>" for a, b, c in REPORT_CAUGHT)
    checks = "".join(f"<li>{E(c)}</li>" for c in REPORT_CHECKS)
    return (f'<section id="parts-of"><h2>What goes in, in this order</h2><ol class="anat">{parts}</ol></section>'
            f'<section id="shape"><h2>Pick the picture from the question</h2><div class="wrap"><table><tr><th>The question</th><th>Draw</th></tr>{shapes}</table></div>'
            f'<p class="s gap-t">If none fits, design a new one and add it here. If a sentence answers faster, write the sentence.</p></section>'
            f'<section id="caught"><h2>What review caught</h2><div class="wrap"><table><tr><th>First draft</th><th>After review</th><th>Rule</th></tr>{caught}</table></div></section>'
            f'<section id="ready"><h2>Before it ships</h2><ul class="risks s">{checks}</ul></section>')

def design_page(gov, rows, logo, mtime):
    streams = workstreams(gov, rows)
    live_asks = asks(gov, streams)
    sample_ask = live_asks[:1] if live_asks else [{
        "text": "Review the proposed custom report layout. Approve before building a custom page.",
        "ws": streams[0]["id"] if streams else "portfolioapp",
        "name": streams[0]["name"] if streams else "Portfolio app",
        "asof": "",
    }]
    sample_ws = []
    if streams:
        active_s, parked_s = split(streams)
        sample_ws = (active_s[:1] + (active_s[1:2] or parked_s[:1]))[:2]
    if not sample_ws:
        sample_ws = [{
            "id": "example", "name": "Example workstream", "priority": 1, "state": "working",
            "line": "Reading remaining items; no finish date yet.", "done": 4, "total": 9,
            "health": {"label": "At risk"},
        }]

    toc_items = (
        ("prefs", "Preferences"), ("brand", "Brand"), ("colour", "Colour"),
        ("type", "Type and space"), ("states", "State and health"), ("parts", "Parts"),
        ("charts", "Charts"), ("words", "Words"), ("pages", "Pages"),
        ("borrow", "Borrowed"), ("gone", "Removed"),
    )
    toc = "".join(f'<a href="#{k}">{label}</a>' for k, label in toc_items)
    prefs = "".join(
        f'<div class="op"><b>{i}</b><div><h3>{E(o[0])}</h3><p>{E(o[1])}</p>'
        f'<p class="why"><b>Why.</b> {E(o[2])}</p><p class="not">{E(o[3])}</p></div></div>'
        for i, o in enumerate(DESIGN_PREFS, 1))
    swatches = "".join(
        f'<div><i style="background:var({tok})"></i><b>{E(name)} <span class="m" style="display:inline" data-tok="{tok}"></span></b>'
        f'<span class="s">{E(desc)}</span></div>'
        for tok, name, desc in DESIGN_TOKENS)
    type_rows = "".join(
        f'<p style="font-size:var({tok});font-weight:{wt};padding:5px 0;display:flex;gap:12px;align-items:baseline">'
        f'<span style="flex:1">{E(desc)}</span><span class="m" data-tok="{tok}"></span></p>'
        for tok, desc, wt in DESIGN_TYPE)
    state_rows = "".join(
        f'<li>{glyph(k)}<span><b>{SAY[k]}.</b> <span class="s">{E(desc)}</span></span></li>'
        for k, desc in (
            ("working", "Work is moving, here or at an outside service"),
            ("idle", "Open, and nothing is moving"),
            ("paused", "Stopped on purpose. Say who and until when"),
            ("closed", "Finished, or ended by you"),
        ))
    ask_sample_html = ask_list(sample_ask).replace("<section><h2>Needs you <span class=\"count\">1</span></h2>", "").replace("</section>", "")
    sample_ws_html = "".join(ws_row(w) for w in sample_ws)
    do_bars = (
        bar((("done", 10), ("live", 7), ("", 4)), "10 done, 7 in progress, 4 not started")
        + '<p class="m key-note">10 done, 7 in progress, 4 not started</p>'
        + bar((("done", 19.69), ("est", 74.31), ("", 21)), "$19.69 spent, about $94 projected, cap $115", "cap")
        + '<p class="m key-note">$19.69 spent. Dotted: about $94 in total, estimated. Cap $115</p>'
    )
    dont_gauge = (
        '<svg width="150" height="84" viewBox="0 0 150 84" role="img" aria-label="Example of a gauge, not to be used">'
        '<path d="M15 78a60 60 0 0 1 120 0" fill="none" stroke="var(--track)" stroke-width="12"/>'
        '<path d="M15 78a60 60 0 0 1 8.4-30.6" fill="none" stroke="var(--ink3)" stroke-width="12"/>'
        '<text class="b" x="75" y="72" text-anchor="middle">17%</text></svg>'
        '<p class="m key-note">A gauge takes more room to say less: the estimate and the cap are gone.</p>'
    )

    body = (
        '<div><p class="lead"><b>A good report tells you what was found, what needs you and what is left, in under a minute.</b></p>'
        '<p class="toc" style="margin-top:12px"><a href="#parts-of">What goes in</a><a href="#shape">Pick the picture</a>'
        '<a href="#caught">What review caught</a><a href="#ready">Before it ships</a><a href="#language">Design language</a></p></div>'
        f'{report_guide()}'
        '<section id="language"><h2>Design language</h2><p class="s gap-t">How every page looks and speaks: preferences and reasons, brand, colour, type, state shapes, charts and words.</p>'
        '<details class="more" data-key="language"><summary>Open the design language</summary><div class="lang">'
        f'<div><p class="lead">Portfolio is a <b>calm instrument for one busy person</b>. It should answer in ten seconds, admit what it does not know, and never make you hunt for the thing only you can do.</p>'
        f'<p class="toc" style="margin-top:12px">{toc}</p></div>'
        f'<section id="prefs"><h2>Preferences, and why <span class="m">ten, in order of weight</span></h2>{prefs}</section>'
        f'<section id="brand"><h2>Brand</h2><div class="two" style="margin-top:14px"><div><h3>Name and mark</h3>'
        f'<div class="brand-marks"><img src="/icon.png" width="88" height="88" alt="App icon: navy tile with a cluster of seven hexagons" onerror="this.style.display=\'none\'">'
        f'<span style="width:44px;display:block">{logo}</span><span style="width:20px;display:block">{logo}</span></div>'
        f'<p class="s">The product is <b>Portfolio</b>, one word, no strapline. The mark is a cluster of seven cells: solid cells are work in priority order, outlined cells are work not started. The navy enamel icon is for the Dock only. Inside the app the mark is one ink, never coloured, at least 20 px, with half its width clear around it.</p></div>'
        f'<div><h3>Character</h3><ul class="risks s" style="margin-top:6px">'
        f'<li><b>Calm.</b> One thing per page may be loud: the ask.</li>'
        f'<li><b>Exact.</b> Every number has a unit, a whole and a time.</li>'
        f'<li><b>Candid.</b> Bad news in the first line, in plain words.</li>'
        f'<li><b>Brief.</b> If the owner would not miss it, it goes.</li></ul>'
        f'<p class="s" style="margin-top:10px">Not: a marketing dashboard, a mission control screen, or a cheerful assistant.</p></div></div></section>'
        f'<section id="colour"><h2>Colour <span class="m">each colour has one job</span></h2><div class="sws">{swatches}</div>'
        f'<p class="s" style="margin-top:14px;max-width:72ch">There is no green. Done is ink, because finished work should recede. Colour never carries meaning alone: “over” is written, “at risk” has a triangle, states differ in shape. Dark mode has its own values, chosen for contrast, not inverted.</p></section>'
        f'<section id="type"><h2>Type and space</h2><div class="two" style="margin-top:12px"><div>{type_rows}</div>'
        f'<div class="s"><p><b>Inter</b>, with the system font behind it. Two weights: 400 and 600. Figures line up in columns. Sentence case everywhere; no all-caps headings.</p>'
        f'<p style="margin-top:8px">Space steps: 4, 8, 12, 16, 24, 40. Corners are 6 px, bars 3 px. Text runs to 72 characters at most, pages to 1,000 px. Rows are at least 30 px high, 52 px in the phone’s tab bar.</p></div></div></section>'
        f'<section id="states"><h2>State and health</h2><div class="two" style="margin-top:12px"><ul class="rows ms">{state_rows}</ul>'
        f'<ul class="rows"><li><span><b>On track.</b> <span class="s">Not shown.</span></span></li>'
        f'<li><span><span class="risk">▲ At risk.</span> <span class="s">No finish date, or a limit is being passed.</span></span></li>'
        f'<li><span><span class="off">■ Off track.</span> <span class="s">Will miss its finish line without a decision.</span></span></li>'
        f'<li><span class="s">The manager proposes health and you can overrule it. Until you confirm, it says “proposed”.</span></li></ul></div></section>'
        f'<section id="parts"><h2>Parts <span class="m">the same code the pages use</span></h2>'
        f'<h3>An ask</h3>{ask_sample_html}'
        f'<h3>Nothing to ask</h3><p class="none">Nothing needed.</p>'
        f'<h3>Workstream row</h3><ul class="rows ws">{sample_ws_html}</ul>'
        f'<h3>Change row</h3><ul class="rows chg"><li><time class="m nw">12:42 PM</time><span class="v">Decided</span><span class="x">Raised the provider’s spending limit</span><span class="m w">Core pipeline</span></li></ul>'
        f'<p class="m key-note">Verbs: Shipped, Held, Stopped, Fixed, Asked, Started, Moved, Decided, Noted. Plain bold text, no coloured tags.</p></section>'
        f'<section id="charts"><h2>Charts</h2><div class="dd"><div><p class="tag">Do: show the whole, the limit and the estimate</p>{do_bars}</div>'
        f'<div><p class="tag">Don’t: turn one number into a picture</p>{dont_gauge}</div></div>'
        f'<ul class="risks s" style="margin-top:14px">'
        f'<li>Start with the question. If a sentence answers it faster, write the sentence.</li>'
        f'<li>Bars for amounts, lines for change over time, a dashed line for a limit, a dotted outline for an estimate.</li>'
        f'<li>Put the label on the mark. A key only when there is no room.</li>'
        f'<li>True scale from zero. Two lanes with one denominator when two counts differ in kind.</li>'
        f'<li>Draw at real pixels, so chart text never shrinks on a phone.</li>'
        f'<li>An empty bar is not always work left. Say so when some blanks are expected.</li></ul></section>'
        f'<section id="words"><h2>Words</h2><div class="wrap"><table><tr><th>Write</th><th>Not</th></tr>'
        f'<tr><td>Reading 618 more items</td><td>TASK-4 in progress, batch 60f1c894 accepted</td></tr>'
        f'<tr><td>Finish date not known</td><td>~3.4 h left (+10 unsized)</td></tr>'
        f'<tr><td>You raised the provider’s limit</td><td>Limit raised; owner; PM order</td></tr>'
        f'<tr><td>7 of 306 wrong, over the 2% limit</td><td>2.29% P1</td></tr>'
        f'<tr><td>12:45 PM, under “Wed 23 Dec”</td><td>2026-12-23T20:45Z</td></tr></table></div>'
        f'<p class="s" style="margin-top:12px;max-width:72ch">All times are Pacific. A page carries one “as of” time, in its header. If one part is older, that part says so. The lead is at most 40 words. A page shows at most 450 words before anything is opened. No milestone codes, commit ids or thread names; those belong behind a link.</p></section>'
        f'<section id="pages"><h2>Pages</h2><div class="wrap"><table><tr><th>Page</th><th>Its one question</th><th>Shape</th></tr>'
        f'<tr><td>Overview</td><td>What needs me, and is anything wrong?</td><td>Lead, asks, workstreams, today, quota</td></tr>'
        f'<tr><td>Workstream</td><td>Where is this, and what is left?</td><td>Lead, asks, up to four charts of its own, what is left, what changed, risks</td></tr>'
        f'<tr><td>Schedule</td><td>What has a date?</td><td>Dated events, then what needs sizing</td></tr>'
        f'<tr><td>Quota &amp; pace</td><td>Will we run out?</td><td>The answer, quota against the week, burn, effort</td></tr>'
        f'<tr><td>Changelog</td><td>What happened?</td><td>One list by day, four filters</td></tr>'
        f'<tr><td>Design</td><td>What are the rules and live tokens?</td><td>Preferences, brand, live tokens, parts, charts, words</td></tr></table></div>'
        f'<p class="s" style="margin-top:12px;max-width:72ch"><b>Frame.</b> Sidebar: views, then workstreams in your order, then the inactive ones folded. A number in an indigo square is a count of asks. The last line opens the portfolio manager. Header: title, state, health, priority, a link to its manager, and the time, on one row. <b>Phone.</b> The sidebar becomes a bottom tab bar, in thumb reach.</p></section>'
        f'<section id="borrow"><h2>Borrowed</h2><div class="wrap"><table><tr><th>From</th><th>What</th><th>Why, and where we differ</th></tr>'
        f'<tr><td>Linear</td><td>A health word with a short written update on top; scope, started and completed kept apart; dotted predictions</td><td>Statistics alone do not answer “how is it going?”. We differ: no health colour when healthy, and no predicted date from one sized milestone.</td></tr>'
        f'<tr><td>Figma</td><td>Compare changes: what is different since last time, each change named by kind</td><td>Change is easier to check than state. We use verbs, because “edited” says nothing about a project.</td></tr>'
        f'<tr><td>Basecamp</td><td>Hill charts: unknown work is different from known work</td><td>We keep the idea, as “finish date not known”, and skip the hill. It needs a person to place each dot.</td></tr>'
        f'<tr><td>Juice</td><td>The ask as a strip at the top, priority beside state in the sidebar, warm paper and near-black ink</td><td>Its pills, gauge and large cards are left out. They suit a landing page more than a working tool.</td></tr></table></div></section>'
        f'<section id="gone"><h2>Removed from the earlier app</h2><ul class="risks s">'
        f'<li><b>Portfolio manager’s read.</b> Notes a day old, beside live data they contradicted. The lead sentence replaces it.</li>'
        f'<li><b>Agent time, shipped per day, provider and model columns</b> on the Overview.</li>'
        f'<li><b>Report score chip</b> (“L4, decision-ready”). It grades the report, not the work.</li>'
        f'<li><b>Placeholder bars</b> in the Schedule.</li>'
        f'<li><b>Paragraphs explaining the colours.</b> If a table needs one, the table is wrong.</li>'
        f'<li><b>Emoji icons</b> per workstream. Two workstreams had the same one.</li>'
        f'<li><b>Routine “no change” ticks</b> in the Changelog.</li></ul></section></div></details></section>'
    )
    return head("Design", '<span class="m nw">Version 1</span>', 'values read live from this page · ' + refresh_chip(mtime)) + f'<div class="page">{body}</div>'

# ---------------------------------------------------------------- shared parts

def refresh_chip(mtime):
    return f"<a class='ago' href='/refresh' title='Refresh now' data-ts='{int(mtime)}'>Updated …</a>"

def head(title, status, right):
    return f'<header class="head"><h1>{E(title)}</h1>{status}<span class="m asof">{right}</span></header>'

def bar(parts, label, cls=""):
    segments = "".join(f'<i class="{kind}" style="flex:{size}"></i>' for kind, size in parts if size > 0)
    return f'<div class="bar {cls}" role="img" aria-label="{E(label)}">{segments}</div>'

def mini(w):
    if not w["total"]:
        return '<span class="m">No milestones</span>'
    graph = bar((("done", w["done"]), ("", w["total"] - w["done"])), f'{w["done"]} of {w["total"]} milestones done')
    return f'<span class="mini">{graph}{w["done"]} of {w["total"]}</span>'

def ws_row(w):
    risk = f'<span class="risk">▲ {E(w["health"]["label"])}.</span> ' if w["health"].get("label") else ""
    return (f'<li><span class="n">{w["priority"]}</span>{glyph(w["state"])}<a href="{href(w["id"])}">{E(w["name"])}</a>'
            f'<span class="s l">{risk}{E(w["line"])}</span>{mini(w)}</li>')

# ---------------------------------------------------------------- sidebar

def sidebar(gov, rows, path, logo, env):
    streams = workstreams(gov, rows)
    active, parked = split(streams)
    needs = asks(gov, streams)
    counts = {}
    for a in needs:
        counts[a["ws"]] = counts.get(a["ws"], 0) + 1

    def current(*targets):
        return ' aria-current="page"' if path in targets else ""

    def badge(n):
        return f'<span class="ask" title="Needs you">{n}</span>' if n else ""

    def link(w):
        return (f'<a href="{href(w["id"])}"{current(href(w["id"]))}>{glyph(w["state"])}<span class="t" title="{E(w["name"])}">{E(w["name"])}</span>'
                f'{badge(counts.get(w["id"]))}<span class="n">{w["priority"]}</span></a>')

    views = (f'<a href="/"{current("/", "/portfolio.html")}><span class="t">Overview</span>{badge(len(needs))}</a>'
             f'<a href="/schedule.html"{current("/schedule.html")}><span class="t">Schedule</span></a>'
             f'<a href="/report.html"{current("/report.html")}><span class="t">Quota &amp; pace</span></a>'
             f'<a href="/changelog.html"{current("/changelog.html")}><span class="t">Changelog</span></a>'
             f'<a href="/design"{current("/design", "/design.html")}><span class="t">Design</span></a>')
    opened = " open" if any(path == href(w["id"]) for w in parked) else ""
    folded = (f'<details class="ws-group"{opened}><summary>Not active<span class="n">{len(parked)}</span></summary>'
              f'{"".join(link(w) for w in parked)}</details>') if parked else ""
    last = max((r["ts"] for r in rows.values()), default=time.time())
    mgr = settings(gov).get("managerThread") or MANAGER
    mgr_link = f'<a class="act" href="t3code://threads/{env}/{mgr}">Ask the portfolio manager ↗</a><br>' if (env and mgr) else ""
    return (f'<nav class="sb"><div class="navbtns"><button onclick="history.back()" title="Back">←</button>'
            f'<button onclick="history.forward()" title="Forward">→</button></div>'
            f'<a class="brand" href="/">{logo}Portfolio</a><div class="nav">{views}</div><h6>Workstreams</h6>'
            f'<div class="nav">{"".join(link(w) for w in active)}{folded}</div><div class="grow"></div>'
            f'<p class="foot">{mgr_link}{refresh_chip(last)}</p></nav>')

# ---------------------------------------------------------------- overview

def overview(gov, rows, mtime):
    streams = workstreams(gov, rows)
    active, parked = split(streams)
    names = {w["id"]: w["name"] for w in streams}
    q = quota(gov)

    working = [w for w in streams if w["state"] == "working"]
    number = {0: "No", 1: "One", 2: "Two", 3: "Three", 4: "Four", 5: "Five", 6: "Six"}.get(len(working), str(len(working)))
    lead = f'{number} workstream{" is" if len(working) == 1 else "s are"} working.'
    at_risk = [w for w in streams if w["health"].get("label")]
    for w in at_risk[:2]:
        reason = w["health"].get("reason", "")
        lead += f' <b>{E(w["name"])}</b> is {E(w["health"]["label"].lower())}' + (f": {E(reason)}." if reason else ".")
    short_on = [x for x in q if x["risk"] == "High risk"]
    if short_on:
        lead += " " + " and ".join(f'<b>{x["name"]}</b>' for x in short_on) + (" is" if len(short_on) == 1 else " are") + " on pace to run out before reset."

    midnight = dt.datetime.now(PT).replace(hour=0, minute=0, second=0, microsecond=0).timestamp()
    today = changes(since=midnight)[:6]
    folded = ""
    if parked:
        folded = (f'<details class="more"><summary>{len(parked)} not active: paused, closed or empty</summary>'
                  f'<ul class="rows ws">{"".join(ws_row(w) for w in parked)}</ul></details>')
    body = (f'<div><p class="lead">{lead}</p></div>{ask_list(asks(gov, streams))}'
            f'<section><h2>Workstreams <span class="m">your priority order</span></h2>'
            f'<ul class="rows ws">{"".join(ws_row(w) for w in active)}</ul>{folded}</section>'
            f'<section><h2>Changed today <span class="m"><a href="/changelog.html">All changes</a></span></h2>{change_list(today, names, days=False)}</section>'
            f'<section><h2>Quota <span class="m"><a href="/report.html">Quota &amp; pace</a></span></h2>{quota_list(q)}</section>'
            f'{checks_block(problems(), names)}')
    return head("Overview", "", refresh_chip(mtime)) + f'<div class="page">{body}</div>'

# ---------------------------------------------------------------- checks and sources

def checks_block(found, names=None):
    checked = read_json(f"{DATA}/facts/checks.json").get("checkedAt")
    if not checked:
        return '<section id="checks"><h2>Data checks</h2><p class="none">Not run yet.</p></section>'
    fails = sum(1 for p in found if p["level"] == "fail")
    try:
        idle = (dt.datetime.now(PT) - dt.datetime.fromisoformat(checked)).total_seconds() / 60
    except (ValueError, TypeError):
        idle = None
    stopped = ("" if idle is not None and idle <= 30 else
               f'<p class="s"><span class="off">Checks have stopped.</span> Last run {E(stamp(checked))}; do not rely on the figures.</p>')
    items = "".join(
        f'<li><span class="v {"off" if p["level"] == "fail" else "risk"}">{"Wrong or stale" if p["level"] == "fail" else "Check"}</span>'
        f'<span>{E(p["text"])}</span><span class="m">{E((names or {}).get(p["ws"], ""))}</span></li>'
        for p in sorted(found, key=lambda p: p["level"] != "fail"))
    summary = f"{len(found)} to look at, {fails} wrong or stale" if found else "All passed"
    body = f'<details class="more" data-key="checks"><summary>{summary}</summary><ul class="rows checks">{items}</ul></details>' if found else ("" if stopped else f'<p class="none">{summary}.</p>')
    return f'<section id="checks"><h2>Data checks <span class="m">run {E(stamp(checked))}</span></h2>{stopped}{body}</section>'

def sources_block(figures):
    rows = "".join(
        f'<tr><td>{E(k)}</td><td>{E(number(f["value"]) if not isinstance(f["value"], list) else str(len(f["value"])) + " rows")}</td>'
        f'<td>{"Measured" if f["kind"] == "measured" else "<span class=risk>Reported</span>"}</td>'
        f'<td>{E(f["source"])}{E(", " + stamp(f["at"])) if f.get("at") else ""}</td><td class="nw">{E(stamp(f["observedAt"]))}</td></tr>'
        for k, f in sorted(figures.items()))
    return ('<section><h2>Where the figures come from</h2><details class="more" data-key="sources">'
            f'<summary>{len(figures)} figures</summary><div class="wrap"><table><tr><th>Figure</th><th>Value</th><th>Kind</th><th>Source</th><th>Read</th></tr>{rows}</table></div></details></section>')

# ---------------------------------------------------------------- workstream report

def trials_block(data, spend):
    total, live, queued = data["total"], data.get("live", 0), data.get("queued", 0)
    reading, todo = data.get("reading", 0), data.get("unread", 0)
    rest = max(0, total - live - queued - reading - todo)
    keys = [("done", live, "live on the site"), ("live", queued, "waiting to publish"), ("live", reading, "being read"),
            ("", todo, "not read yet")]
    no_source, held = data.get("noSource", 0), data.get("unlandable", 0)
    if rest and no_source + held == rest:
        keys += [("", no_source, "no source to read"), ("", held, "nothing passed audit")]
    else:
        keys.append(("", rest, "not live, reason not broken down"))
    keys = [k for k in keys if k[1]]
    label = ", ".join(f"{n:,} {text}" for _, n, text in keys)
    out = (f'<h2>Trials <span class="m">{total:,} in all</span></h2>' + bar([(k, n) for k, n, _ in keys], label)
           + '<div class="key">' + "".join(f'<div><b>{n:,}</b><span class="m"><span class="sw {k}"></span>{text}</span></div>' for k, n, text in keys) + "</div>")
    if spend:
        spent, cap = spend["spent"], spend["cap"]
        projected = spend.get("projected")
        parts = [("done", spent)]
        if projected:
            parts.append(("est", max(0, projected - spent)))
        parts.append(("", max(0, cap - max(spent, projected or 0))))
        note = f"<b>${spent:,.2f}</b> spent." + (f" Dotted: about <b>${projected:,.0f}</b> in total, an estimate." if projected else "")
        out += (f'<h3>Spend <span class="m">cap ${cap:,.0f}</span></h3>' + bar(parts, f"${spent:,.2f} spent of a ${cap:,.0f} cap", "cap")
                + f'<p class="s">{note}</p>')
    return f"<section>{out}</section>"

def left_block(items, names, after=(), spent=None, jump_label=""):
    if not items:
        return '<section><h2>What is left</h2><p class="none">No milestones set.</p></section>'
    done = [m for m in items if m.get("status") == "done"]
    doing = [m for m in items if m.get("status") == "in-progress"]
    later = [m for m in items if m.get("status") not in ("done", "in-progress")]
    open_ms = doing + later
    unsized = [m for m in open_ms if m.get("estHoursLeft") is None]
    if not open_ms:
        finish = ""
    elif unsized:
        finish = "<b>Finish date not known.</b>"
    else:
        finish = f'<b>About {sum(m["estHoursLeft"] for m in open_ms):.0f} h of work left.</b>'

    def name(m):
        return E(names.get(m.get("id")) or m.get("name", m.get("id", "")))

    def row(m):
        size = m.get("estHoursLeft")
        note = f'<span class="m">{size:g} h</span>' if size else ""
        return f'<li title="{E(m.get("basis", ""))}">{glyph("working" if m.get("status") == "in-progress" else "idle")}<span>{name(m)}</span>{note}</li>'

    shown = open_ms[:5]
    rest = open_ms[5:]
    more = ""
    if rest:
        more = (f'<details class="more"><summary>The other {len(rest)} open milestones</summary>'
                f'<ul class="rows ms">{"".join(row(m) for m in rest)}</ul></details>')
    graph = bar((("done", len(done)), ("live", len(doing)), ("", len(later))),
                f"{len(done)} done, {len(doing)} in progress, {len(later)} not started")
    jump = f'<button type="button" class="jump-link" data-jump-tab="work">{E(jump_label)}</button>' if jump_label else ""
    if not open_ms:
        cost = f" <b>${spent:,.2f}</b> spent." if spent is not None else ""
        handed = "".join(f'<li>{glyph("idle")}<span>{E(a["text"])}</span><a class="act" href="{href(a["ws"])}">{E(a["note"])}</a></li>' for a in after)
        handed = f'<h3>Handed on</h3><ul class="rows ms">{handed}</ul>' if handed else ""
        list_done = "".join(f'<li title="{E(m.get("basis", ""))}">{name(m)}</li>' for m in done)
        return (f'<section><h2>What is left <span class="m">{len(items)} milestones</span></h2>{graph}'
                f'<p class="sum"><b>All {len(done)} done.</b>{cost}</p>{handed}'
                f'<details class="more" data-key="done"><summary>What was done</summary><ul class="s">{list_done}</ul></details>{jump}</section>')
    return (f'<section><h2>What is left <span class="m">{len(items)} milestones</span></h2>{graph}'
            f'<p class="sum"><b>{len(done)} done</b>, {len(doing)} in progress, {len(later)} not started. {finish}</p>'
            f'<ul class="rows ms">{"".join(row(m) for m in shown)}</ul>{more}{jump}</section>')

def error_chart(data):
    waves, limit = data["waves"], data.get("limit", 2)
    width, height, left, right, top, bottom = 460, 214, 34, 30, 14, 28
    peak = max(max(w["code"], w["model"], w.get("held") or 0) for w in waves)
    ceil = max(4, int(peak) + 1)  # whole percents above the worst figure
    step = (width - left - right) / max(1, len(waves) - 1)

    def x(i):
        return left + i * step

    def y(v):
        return top + (ceil - v) / ceil * (height - top - bottom)

    out = []
    for v in range(ceil + 1):
        if v == limit:
            continue
        out.append(f'<line x1="{left}" x2="{width - right + 10}" y1="{y(v):.1f}" y2="{y(v):.1f}" stroke="var(--line)"/>'
                   f'<text x="{left - 8}" y="{y(v) + 4:.1f}" text-anchor="end">{v}%</text>')
    out.append(f'<line x1="{left}" x2="{width - right + 10}" y1="{y(limit):.1f}" y2="{y(limit):.1f}" stroke="var(--ink2)" stroke-width="1.5" stroke-dasharray="6 4"/>'
               f'<text class="b" x="{left - 8}" y="{y(limit) + 4:.1f}" text-anchor="end">{limit}%</text>')
    for key, colour in (("code", "var(--ink)"), ("model", "var(--live)")):
        points = [(x(i), y(w[key])) for i, w in enumerate(waves)]
        out.append(f'<path d="M{"L".join(f"{a:.1f} {b:.1f}" for a, b in points)}" fill="none" stroke="{colour}" stroke-width="2"/>')
        for (a, b), w in zip(points, waves):
            out.append(f'<circle cx="{a:.1f}" cy="{b:.1f}" r="4.5" fill="{colour}" stroke="var(--bg)" stroke-width="2"><title>{E(w["name"])}: {w[key]:.2f}%</title></circle>')
    last = len(waves) - 1
    held = [i for i, w in enumerate(waves) if w.get("held")]
    for i, w in enumerate(waves):
        # Label the first and last wave; hover gives the rest.
        if i in (0, last):
            high = max(("code", "model"), key=lambda k: w[k])
            for key in ("code", "model"):
                dy = -9 if key == high else 17
                anchor = "start" if i == 0 else "end"
                out.append(f'<text x="{x(i) + (8 if i == 0 else 6):.1f}" y="{y(w[key]) + dy:.1f}" text-anchor="{anchor}">{w[key]:.2f}%</text>')
        if w.get("held"):
            a, b = x(i), y(w["held"])
            out.append(f'<path d="M{a:.1f} {b - 6:.1f}l6 6-6 6-6-6z" fill="var(--bg)" stroke="var(--over)" stroke-width="2"><title>{E(w["name"])}, from papers: {w["held"]:.2f}%</title></path>')
            if i == held[-1]:  # one label; hover gives the others
                out.append(f'<text class="b" x="{a + 11:.1f}" y="{b + 4:.1f}">{w["held"]:.2f}% from papers, held</text>')
        anchor = "start" if i == 0 else "end" if i == last else "middle"
        out.append(f'<text x="{x(i):.1f}" y="{height - 6}" text-anchor="{anchor}">{E(w["name"])}</text>')
    label = "Serious error rate by wave. " + "; ".join(f'{w["name"]}: copied by code {w["code"]:.2f}%, read by the model {w["model"]:.2f}%' for w in waves)
    table = "".join(f'<tr><td>{E(w["name"])}</td><td>{w["code"]:.2f}%</td><td>{w["model"]:.2f}%</td><td>{format(w["held"], ".2f") + "%" if w.get("held") else "—"}</td></tr>' for w in waves)
    return (f'<section><h2>Serious errors <span class="m">over {limit}% is held back</span></h2>'
            f'<div class="plot"><svg viewBox="0 0 {width} {height}" role="img" aria-label="{E(label)}">{"".join(out)}</svg></div>'
            f'<p class="m legend"><span class="sw done"></span>copied by code &nbsp; <span class="sw live"></span>read by the model</p>'
            f'<p class="s">{rich(data.get("note", ""))}</p>'
            f'<details class="more"><summary>Figures behind the chart</summary><table><tr><th>Wave</th><th>Copied by code</th><th>Read by the model</th><th>From papers</th></tr>{table}</table></details></section>')

def fields_block(data):
    rows = "".join(
        f'<span>{E(n)}</span><span class="tr" role="img" aria-label="{a}% before, {b}% now"><i style="width:{b}%"></i><u style="width:{a}%"></u></span>'
        f'<span class="v"><span class="m">+{b - a:.1f}</span>&ensp;<b>{b:.1f}%</b></span>' for n, a, b in data["rows"])
    readers = f'<details class="more"><summary>What readers see</summary><p class="s">{E(data["readers"])}</p></details>' if data.get("readers") else ""
    return (f'<section><h2>Fields filled <span class="m">share of records, {E(data.get("when", ""))}</span></h2><div class="cov">{rows}</div>'
            f'<p class="m legend"><span class="sw done"></span>before &nbsp; <span class="sw live"></span>added</p>'
            f'<p class="s">{E(data.get("note", ""))}</p>{readers}</section>')

def written_changes(items, figures):
    """Plain lines the manager wrote, newest first, in place of log lines meant for other agents."""
    def row(c):
        day, clock = stamp(c["at"]).split(", ")
        return (f'<li><time class="m nw" title="{E(day)}">{E(clock.replace(" PT", ""))}</time><span class="v">{E(c["verb"])}</span>'
                f'<span class="x">{E(fill(c["text"], figures))}</span></li>')
    def by_day(some):
        out, day = "", None
        for c in some:
            label = stamp(c["at"]).split(", ")[0]
            if label != day:
                out += ("</ul>" if day else "") + f'<p class="day">{E(label)}</p><ul class="rows chg nows">'
                day = label
            out += row(c)
        return out + "</ul>"
    rest = items[3:]
    more = f'<details class="more" data-key="earlier"><summary>Earlier</summary><div>{by_day(rest)}</div></details>' if rest else ""
    return f'<section><h2>What changed <span class="m"><a href="/changelog.html">All changes</a></span></h2>{by_day(items[:3])}{more}</section>'

def has_report(ws):
    return bool(view(ws)) and bool(facts(ws))

def chart_data(data, figures):
    """Blocks for the page, from figures. A block whose figures are missing is left out."""
    get = lambda key: (figures.get(key) or {}).get("value")
    trials = spend = errors = fields = None
    if get("trials.total") is not None and get("trials.live") is not None:
        trials = {"total": get("trials.total"), "live": get("trials.live"), "queued": max(0, get("trials.queued")),
                  "noSource": get("trials.noSource") or 0, "unlandable": get("trials.unlandable") or 0}
    if get("spend.spent") is not None:
        spend = {"spent": get("spend.spent"), "cap": get("spend.cap")}
    waves = [{"name": f"Wave {n}", "code": get(f"errors.wave{n}.code"), "model": get(f"errors.wave{n}.model"), "paper": get(f"errors.wave{n}.paper")}
             for n in range(1, 100) if get(f"errors.wave{n}.code") is not None and get(f"errors.wave{n}.model") is not None]
    if waves and data.get("errors"):
        limit = data["errors"].get("limit", 2)
        for w in waves:
            w["held"] = w["paper"] if w["paper"] and w["paper"] > limit else None
        errors = {"limit": limit, "note": fill(data["errors"].get("note", ""), figures), "waves": waves}
    if get("fields.coverage"):
        extra = data.get("fields") or {}
        fields = {"rows": get("fields.coverage"), "when": extra.get("when", ""),
                  "note": fill(extra.get("note", ""), figures), "readers": fill(extra.get("readers", ""), figures)}
    return trials, spend, errors, fields

# ---------------------------------------------------------------- v2 workstream tabs (Brief, Retrospective, Work)

def ws_activity(gov, ws):
    """Extract live threads, 7-day commits and resource summary from generated ws-<id>.html."""
    out = {"open": [], "settled": [], "commit_days": [], "recent_commits": [], "resources": ""}
    try:
        with open(os.path.join(gov, f"ws-{ws}.html"), errors="ignore") as handle:
            page = handle.read()
    except OSError:
        return out

    def parse_threads(heading):
        m = re.search(rf"<h2>{re.escape(heading)}</h2><table>(.*?)</table>", page, re.S)
        if not m:
            return []
        rows = []
        for tr in re.findall(r"<tr>(.*?)</tr>", m[1], re.S):
            if "<th" in tr or "colspan" in tr:
                continue
            tds = re.findall(r"<td[^>]*>(.*?)</td>", tr, re.S)
            if len(tds) < 5:
                continue
            link = re.search(r"<a\s+href=['\"]([^'\"]+)['\"][^>]*>(.*?)</a>", tds[0], re.S)
            if link:
                th_href = html.unescape(link[1])
                title = html.unescape(re.sub(r"<[^>]+>", "", link[2])).rstrip(" ↗").strip()
            else:
                th_href = ""
                title = html.unescape(re.sub(r"<[^>]+>", "", tds[0])).strip()
            clean = lambda s: html.unescape(re.sub(r"<[^>]+>", "", s)).strip()
            rows.append({
                "href": th_href, "title": title, "model": clean(tds[1]),
                "status": clean(tds[2]), "hours": clean(tds[3]), "last": clean(tds[4]),
            })
        return rows

    out["open"] = parse_threads("Open threads")
    out["settled"] = parse_threads("Settled this week")

    ship = re.search(r"<h2>Shipped \(commits to fork/main, 7 days\)</h2>(.*?)(?=<h2>|</details>)", page, re.S)
    if ship:
        for count, label in re.findall(r"<title>(\d+) commit\(s\), ([^<]+)</title>", ship[1]):
            out["commit_days"].append({"count": int(count), "label": html.unescape(label).strip()})

    rec = re.search(r"<h2>Recent commits</h2><ul[^>]*>(.*?)</ul>", page, re.S)
    if rec:
        for li in re.findall(r"<li[^>]*>(.*?)</li>", rec[1], re.S):
            if "No matching commits" in li:
                continue
            dm = re.search(r"<span class=['\"]dim['\"]>(.*?)</span>\s*(.*)", li, re.S)
            if dm:
                when = html.unescape(re.sub(r"<[^>]+>", "", dm[1])).replace(" PT", "").strip()
                text = html.unescape(re.sub(r"<[^>]+>", "", dm[2])).strip()
                out["recent_commits"].append({"when": when, "text": text})

    res = re.search(r"<h2>Resources this week</h2><p>(.*?)</p>", page, re.S)
    if res:
        out["resources"] = html.unescape(re.sub(r"<[^>]+>", "", res[1])).strip()
    return out


def brief_panel(b, hidden=True):
    is_frozen = b.get("status") == "frozen"
    amends = b.get("amendments") or []
    status_text = f"Frozen at close ({b['frozenAt']})" if is_frozen and b.get("frozenAt") else ("Frozen at close" if is_frozen else "Live")
    meta = (f'<div class="brief-meta">'
            f'<span><b>Maintained by</b> {E(b.get("maintainer", ""))}</span>'
            f'<span><b>Written</b> {E(b.get("writtenAt", ""))}</span>'
            f'<span><b>Amendments</b> {len(amends)} dated</span>'
            f'<span><b>Status</b> {E(status_text)}</span></div>')
    parts = [meta]
    if b.get("problem"):
        ps = "".join(f"<p>{rich(p)}</p>" for p in b["problem"])
        parts.append(f'<section><h2>Problem</h2><div class="prose">{ps}</div></section>')
    if b.get("audience"):
        ps = "".join(f"<p>{rich(p)}</p>" for p in b["audience"])
        parts.append(f'<section><h2>Who it is for</h2><div class="prose">{ps}</div></section>')
    goals_html = ""
    if b.get("goals"):
        rows = "".join(
            f'<li><span class="gid">{E(g.get("id", ""))}</span><div><b>{E(g.get("text", ""))}</b>'
            f'<span class="gm">{E(g.get("measure", ""))}</span></div></li>'
            for g in b["goals"])
        written = f'original {E(b["writtenAt"].split()[0] + " " + b["writtenAt"].split()[1])}' if len((b.get("writtenAt") or "").split()) >= 2 else "original"
        goals_html = f'<section><h2>Goals <span class="m">{written}</span></h2><ul class="goal-list">{rows}</ul></section>'
    nongoals_html = ""
    if b.get("nonGoals"):
        rows = "".join(f'<li><span class="dash">–</span><span>{E(n)}</span></li>' for n in b["nonGoals"])
        nongoals_html = f'<section><h2>Non-goals <span class="m">explicitly out of scope</span></h2><ul class="nongoals">{rows}</ul></section>'
    if goals_html or nongoals_html:
        parts.append(f'<div class="two">{goals_html}{nongoals_html}</div>' if goals_html and nongoals_html else (goals_html or nongoals_html))
    if b.get("strategy"):
        ps = "".join(f"<p>{rich(p)}</p>" for p in b["strategy"])
        parts.append(f'<section><h2>Strategy &amp; how the work gets done</h2><div class="prose">{ps}</div></section>')
    if b.get("finishLine"):
        written = f'preserved from {E(" ".join((b.get("writtenAt") or "").split()[:2]))}' if b.get("writtenAt") else "preserved"
        parts.append(f'<section><h2>Original finish line <span class="m">{written}</span></h2><div class="prose"><p>{rich(b["finishLine"])}</p></div></section>')
    if b.get("decisions"):
        rows = "".join(
            f'<li><span class="dt">{E(d.get("at", ""))}</span><span class="dx"><b>{E(d.get("title", ""))}</b> {E(d.get("detail", ""))}</span></li>'
            for d in b["decisions"])
        parts.append(f'<section><h2>Key decisions</h2><ul class="dec-list">{rows}</ul></section>')
    if amends:
        am_note = "append-only · frozen at close" if is_frozen else "append-only · original brief above stays intact"
        rows = "".join(
            f'<li><div class="ah"><b>{E(a.get("title", ""))}</b>'
            f'<time>{E(a.get("at", ""))}{(" · " + E(a["by"])) if a.get("by") else ""}</time></div>'
            f'<p>{rich(a.get("detail", ""))}</p></li>'
            for a in amends)
        parts.append(f'<section><h2>Amendments <span class="m">{am_note}</span></h2><ul class="amend-list">{rows}</ul></section>')
    hid = " hidden" if hidden else ""
    return f'<div class="page tab-panel" id="panel-brief" role="tabpanel" aria-labelledby="tab-brief" data-panel="brief"{hid}>{"".join(parts)}</div>'


def _is_unfinished_close(r=None, ws_settings=None):
    if r:
        st = (r.get("status") or "").lower()
        cr = (r.get("closedReason") or "").lower()
        sl = (r.get("stateLabel") or "").lower()
        if st in ("paused", "unfinished", "closed_unfinished") or "by owner" in cr or "paused" in cr or "not finished" in sl:
            return True
    if ws_settings:
        cr = (ws_settings.get("closedReason") or "").lower()
        if ws_settings.get("paused") or "by owner" in cr:
            return True
    return False


def retrospective_panel(r, act, total_ms, hidden=False):
    closed_str = stamp(r.get("closedAt", ""))
    unfinished = _is_unfinished_close(r)
    default_state = "Closed by owner · paused (not finished)" if unfinished else "Closed · finished"
    state_label = r.get("stateLabel") or default_state
    parts = [
        f'<div class="frozen-bar"><span><b>{E(state_label)}</b> {E(closed_str)}</span>'
        f'<span>{E(r.get("frozenNote", "Retrospective frozen at close"))}</span></div>'
    ]
    sub = f'<p class="s">{E(r["sub"])}</p>' if r.get("sub") else ""
    parts.append(f'<div><p class="lead">{rich(r.get("lead", ""))}</p>{sub}</div>')
    fu = r.get("followUp")
    if fu:
        parts.append(f'<p class="s">{E(fu.get("text", ""))} <a class="act" href="{E(fu.get("href", "/"))}">{E(fu.get("linkText", "View"))} →</a></p>')
    if r.get("beforeAfter"):
        rows = "".join(
            f'<li><span class="ba-k">{E(row["metric"])}</span><span class="ba-b">{E(row["before"])}</span>'
            f'<span class="ba-arr">→</span><span class="ba-a">{E(row["after"])}</span>'
            f'<span class="ba-n">{E(row.get("note", ""))}</span></li>'
            for row in r["beforeAfter"])
        note = f' <span class="m">{E(r["beforeAfterNote"])}</span>' if r.get("beforeAfterNote") else ""
        parts.append(f'<section><h2>Before → After{note}</h2><ul class="ba-rows">{rows}</ul></section>')
    cs = r.get("caseStudy")
    if cs and cs.get("open"):
        parts.append(report_blocks.render([{"title": cs["title"], "note": cs.get("note", ""), "parts": [{"open": cs["open"]}]}], {}, fill))
    if r.get("costTime"):
        cells = "".join(
            f'<div><span class="st-k">{E(c["label"])}</span><span class="st-v">{E(c["value"])}</span>'
            f'<span class="st-s">{E(c.get("sub", ""))}</span></div>'
            for c in r["costTime"])
        parts.append(f'<section><h2>Cost &amp; time <span class="m">honest accounting of what was and wasn’t tracked</span></h2><div class="stat-strip">{cells}</div></section>')
    if r.get("whatShipped"):
        rows = "".join(
            f'<li><span class="ref">{E(s.get("ref", ""))}</span><span class="sx"><b>{E(s.get("title", ""))}</b> {E(s.get("detail", ""))}</span></li>'
            for s in r["whatShipped"])
        parts.append(f'<section><h2>What shipped</h2><ul class="ship-list">{rows}</ul></section>')
    wdw = r.get("whatDidntWork") or []
    dw = r.get("decisionsWhy") or []
    if wdw or dw:
        left_col = f'<section><h2>What didn’t work</h2><ul class="risks s">{"".join(f"<li>{rich(x)}</li>" for x in wdw)}</ul></section>' if wdw else ""
        right_col = f'<section><h2>Decisions &amp; why</h2><ul class="risks s">{"".join(f"<li>{rich(x)}</li>" for x in dw)}</ul></section>' if dw else ""
        parts.append(f'<div class="two">{left_col}{right_col}</div>' if left_col and right_col else (left_col or right_col))
    if r.get("whatWasLeft"):
        rows = []
        for item in r["whatWasLeft"]:
            detail = f' — {E(item["detail"])}' if item.get("detail") else ""
            if item.get("href"):
                meta_el = f'<a class="act" href="{E(item["href"])}">{E(item.get("meta", "Open"))}</a>'
            else:
                meta_el = f'<span class="m">{E(item.get("meta", ""))}</span>'
            rows.append(f'<li>{glyph("idle")}<span><b>{E(item["title"])}</b>{detail}</span>{meta_el}</li>')
        n_threads = len(act["open"]) + len(act["settled"])
        n_commits = sum(d["count"] for d in act["commit_days"])
        jump_bits = [f"{total_ms} milestones"]
        if n_threads:
            jump_bits.append(f"{n_threads} threads")
        if n_commits:
            jump_bits.append(f"{n_commits} commits")
        jump = f'<button type="button" class="jump-link" data-jump-tab="work">Inspect all {", ".join(jump_bits)} →</button>'
        left_note = r.get("whatWasLeftNote") or ("unfinished when closed" if unfinished else "not part of the closed finish line")
        parts.append(f'<section><h2>What was left <span class="m">{E(left_note)}</span></h2><ul class="rows ms">{"".join(rows)}</ul>{jump}</section>')
    hid = " hidden" if hidden else ""
    return f'<div class="page tab-panel" id="panel-retrospective" role="tabpanel" aria-labelledby="tab-retrospective" data-panel="retrospective"{hid}>{"".join(parts)}</div>'


def work_panel(gov, w, m, data, figures, found, act, hidden=True, r_data=None):
    items = w["items"]
    done = [x for x in items if x.get("status") == "done"]
    open_ms = [x for x in items if x.get("status") != "done"]
    is_closed = w["state"] == "closed"
    unfinished = is_closed and _is_unfinished_close(r_data, w["settings"])
    n_open_t, n_settled_t = len(act["open"]), len(act["settled"])
    total_commits = sum(d["count"] for d in act["commit_days"])

    # Stat strip (3 columns)
    ms_sub = (f"{len(open_ms)} unfinished when closed" if unfinished else f"{len(open_ms)} optional left out of finish line") if (is_closed and open_ms) else (
        "" if is_closed else (
            f"{len(open_ms)} open" + (f" · ~{sum(x['estHoursLeft'] for x in open_ms if x.get('estHoursLeft') is not None):g} h est. left"
                                      if open_ms and all(x.get("estHoursLeft") is not None for x in open_ms) else "")))
    stat1 = f'<div><span class="st-k">Milestones</span><span class="st-v">{len(done)} of {len(items)} done</span><span class="st-s">{E(ms_sub or "All done")}</span></div>'
    spent_val = (figures.get("cost.spent") or figures.get("spend.spent") or {}).get("value")
    cap_val = (figures.get("cost.cap") or figures.get("spend.cap") or {}).get("value")
    if spent_val is not None:
        cap_s = f" of ${cap_val:,.0f}" if cap_val else ""
        rem_s = f"${max(0, cap_val - spent_val):,.2f} remaining" if cap_val else "ledger counted"
        stat2 = f'<div><span class="st-k">Spend (ledger counted)</span><span class="st-v">${spent_val:,.2f}{cap_s}</span><span class="st-s">{E(rem_s)}</span></div>'
    else:
        stat2 = f'<div><span class="st-k">Threads (7 d)</span><span class="st-v">{n_open_t} open · {n_settled_t} settled</span><span class="st-s">{E(act["resources"] or "No recent run time")}</span></div>'
    if total_commits > 0:
        peak = max(act["commit_days"], key=lambda d: d["count"])
        stat3 = f'<div><span class="st-k">Commits (7 d)</span><span class="st-v">{total_commits} to fork/main</span><span class="st-s">Peak {peak["count"]} on {E(peak["label"].replace(" PT", ""))}</span></div>'
    else:
        eff_map = dict(effort(gov))
        hrs = eff_map.get(w["name"])
        hrs_val = f"{hrs} agent-h" if hrs else (act["resources"] or "Not recorded")
        hrs_sub = f"{act['resources']} · includes waiting" if hrs and act["resources"] else "includes waiting"
        stat3 = f'<div><span class="st-k">Agent run time (7 d)</span><span class="st-v">{E(hrs_val)}</span><span class="st-s">{E(hrs_sub)}</span></div>'

    parts = [f'<div class="stat-strip">{stat1}{stat2}{stat3}</div>']

    # Milestones list with filters
    labels = {k: fill(v, figures) for k, v in (data.get("names") or {}).items()}
    open_label = f"Unfinished ({len(open_ms)})" if unfinished else (f"Optional ({len(open_ms)})" if is_closed else f"Open ({len(open_ms)})")
    ms_rows = []
    for x in items:
        st = x.get("status") or "todo"
        norm_st = "done" if st == "done" else ("in_progress" if st in ("in-progress", "in_progress") else "todo")
        g_state = "closed" if norm_st == "done" else ("working" if norm_st == "in_progress" else "idle")
        est = x.get("estHoursLeft")
        est_s = "–" if norm_st == "done" else (f"{est:g} h" if est is not None else ("opt." if (is_closed and not unfinished) else "–"))
        title = labels.get(x.get("id")) or x.get("name", x.get("id", ""))
        basis = x.get("basis") or ""
        basis_html = f'<span class="mb">{E(basis)}</span>' if basis else ""
        ms_rows.append(
            f'<li data-status="{norm_st}">{glyph(g_state)}'
            f'<span class="mt"><span class="mid">{E(x.get("id", ""))}</span><b>{E(title)}</b></span>'
            f'<span class="m nw">{E(est_s)}</span>{basis_html}</li>')
    ms_note = f"{len(items)} total" + (" · frozen" if is_closed else "")
    parts.append(
        f'<section><div class="work-bar"><h2>Milestones <span class="m">{ms_note}</span></h2>'
        f'<div class="filters" role="group" aria-label="Filter milestones">'
        f'<button type="button" data-ms-filter="all" aria-pressed="true">All ({len(items)})</button>'
        f'<button type="button" data-ms-filter="open" aria-pressed="false">{open_label}</button>'
        f'<button type="button" data-ms-filter="done" aria-pressed="false">Done ({len(done)})</button>'
        f'</div></div><ul class="ms-work">{"".join(ms_rows)}</ul></section>')

    # Threads
    def render_threads(rows):
        out = []
        for t in rows:
            run_cls = " run" if t["status"] == "running" else ""
            if t["href"]:
                link = f'<a href="{E(t["href"])}" title="Open in T3 Code">{E(t["title"])}<span class="ext">↗</span></a>'
            else:
                link = E(t["title"])
            out.append(
                f'<li><span class="th-t">{link}</span>'
                f'<span class="th-m m">{E(t["model"])}</span>'
                f'<span class="th-st{run_cls}">{E(t["status"])}</span>'
                f'<span class="th-num">{E(t["hours"])}</span>'
                f'<span class="th-num">{E(t["last"])}</span></li>')
        return f'<ul class="threads">{"".join(out)}</ul>'

    if act["open"]:
        parts.append(f'<section><h2>Open threads <span class="m">{n_open_t} · desktop links open T3 Code</span></h2>{render_threads(act["open"])}</section>')
    if act["settled"]:
        shown_s = act["settled"][:12]
        s_note = f"{n_settled_t} total · {len(shown_s)} newest shown" if n_settled_t > len(shown_s) else f"{n_settled_t} settled this week"
        parts.append(f'<section><h2>Settled this week <span class="m">{s_note}</span></h2>{render_threads(shown_s)}</section>')

    # Commits
    if total_commits > 0:
        peak_c = max(d["count"] for d in act["commit_days"]) or 1
        bars = "".join(
            f'<span{" class=on" if d["count"] > 0 else ""} style="height:{max(4, round(d["count"] / peak_c * 100))}%" title="{E(d["label"])}: {d["count"]}"></span>'
            for d in act["commit_days"])
        aria = "Commits per day: " + ", ".join(f"{d['label']}: {d['count']}" for d in act["commit_days"])
        log_html = ""
        if act["recent_commits"]:
            c_rows = "".join(f'<li><span class="m">{E(c["when"])}</span> {E(c["text"])}</li>' for c in act["recent_commits"][:12])
            log_html = f'<details class="more" data-key="commits"><summary>Recent commit log ({len(act["recent_commits"])})</summary><ul class="ev-list">{c_rows}</ul></details>'
        parts.append(f'<section><h2>Shipped commits <span class="m">{total_commits} matching in 7 days</span></h2><div class="commit-bars" role="img" aria-label="{E(aria)}">{bars}</div>{log_html}</section>')

    # Evidence & artifacts
    links = m.get("links") or []
    if links:
        ev_rows = []
        for item in links:
            if isinstance(item, dict):
                lbl = item.get("label") or item.get("url") or ""
                url = item.get("url") or ""
                if url.startswith("t3code://"):
                    ev_rows.append(f'<li><a class="act" href="{E(url)}">{E(lbl)} ↗</a></li>')
                else:
                    clean_url = url.replace("file://", "")
                    ev_rows.append(f'<li><b>{E(lbl)}:</b> <code>{E(clean_url)}</code></li>')
            else:
                ev_rows.append(f'<li><code>{E(str(item))}</code></li>')
        parts.append(f'<section><h2>Evidence &amp; artifacts</h2><ul class="ev-list">{"".join(ev_rows)}</ul></section>')

    if figures:
        parts.append(sources_block(figures))
    if figures or found:
        parts.append(checks_block(found))
    parts.append(f'<p class="m"><a class="act" href="{href(w["id"])}?full=1">Full manager report: goals, threads, evidence</a></p>')
    hid = " hidden" if hidden else ""
    return f'<div class="page tab-panel" id="panel-work" role="tabpanel" aria-labelledby="tab-work" data-panel="work"{hid}>{"".join(parts)}</div>'


def report(gov, rows, ws, mtime, env):
    streams = workstreams(gov, rows)
    w = next(x for x in streams if x["id"] == ws)
    data, m, figures = view(ws), milestones(ws), facts(ws)
    b_data, r_data = brief(ws), retrospective(ws)
    use_tabs = bool(b_data or r_data)
    trials, spend, errors, fields = chart_data(data, figures)
    found = problems(ws)
    names = {s["id"]: s["name"] for s in streams}
    unfinished_close = w["state"] == "closed" and _is_unfinished_close(r_data, w["settings"])
    default_state = "Closed by owner · paused (not finished)" if unfinished_close else SAY[w["state"]]
    state_label = (r_data.get("stateLabel") if r_data else None) or default_state
    badge_glyph = glyph("paused") if unfinished_close else glyph(w["state"])
    status = f'<span class="st">{badge_glyph}{E(state_label)}</span>'
    if w["health"].get("label"):
        proposed = ' <span class="m">proposed</span>' if w["health"].get("proposed") else ""
        review = ' <span class="m">needs review</span>' if w["health"].get("review") else ""
        status += f'<span class="st"><span class="risk">▲ {E(w["health"]["label"])}</span>{proposed}{review}</span>'
    status += f'<span class="m nw">Priority {w["priority"]}</span>'
    managers = w["settings"].get("managers") or []
    if managers:
        status += f'<a class="act" href="t3code://threads/{env}/{managers[0][1]}" title="Open the manager thread in T3 Code">Manager ↗</a>'
    if any(p["level"] == "fail" for p in found):
        status += f'<a class="act off" href="#checks">{sum(1 for p in found if p["level"] == "fail")} figure problem(s)</a>'
    updated = m.get("updated", "")
    if r_data and r_data.get("closedAt"):
        right = f"closed {E(stamp(r_data['closedAt']))} · Frozen · " + refresh_chip(mtime)
    elif data.get("counted"):
        right = f"counted {E(stamp(data['counted']))} · " + refresh_chip(mtime)
    else:
        right = (f"report {E(stamp(updated))} · " if updated else "") + refresh_chip(mtime)

    exec_now = ((m.get("exec") or {}).get("now") or "").strip()
    view_lead = data.get("lead") or data.get("line") or ""
    if view_lead:
        lead_raw, extra_now = view_lead, ""
    elif exec_now:
        parts = re.split(r"(?<=[a-z0-9)\]])\. (?=[A-Z])", exec_now, 1)
        lead_raw = parts[0] + ("." if len(parts) == 2 and not parts[0].endswith(".") else "")
        extra_now = parts[1] if len(parts) == 2 else ""
    else:
        lead_raw, extra_now = w["line"] or m.get("summary") or "", ""
    lead = rich(fill(lead_raw, figures))
    why = w["health"].get("reason", "")
    why = f'<p class="s">At risk because {E(why)}.</p>' if why else (f'<p class="s">{E(extra_now)}</p>' if extra_now else "")
    older = ""
    if data.get("asOf") and figures:
        older = f'<p class="m">Summary text written {E(stamp(data["asOf"]))}. Measured figures are re-read every few minutes; reported ones are typed by a person (see the table at the end).</p>'
    if data.get("sub"):
        why = f'<p class="s">{E(fill(data["sub"], figures))}</p>' + why
    mine = [a for a in asks(gov, streams) if a["ws"] == ws]
    composed = data.get("blocks") if figures else None
    if composed:
        older = ""  # the header and the sources table carry the times
    body = [f'<div><p class="lead">{lead}</p>{why}{older}</div>', ask_list(mine, with_source=False) if mine or not composed else ""]

    act = ws_activity(gov, ws) if use_tabs else None
    n_threads = (len(act["open"]) + len(act["settled"])) if act else 0
    jump_label = f"All {w['total']} milestones" + (f" & {n_threads} threads" if n_threads else "") + " →" if use_tabs else ""

    first = trials_block(trials, spend) if trials else ""
    labels = {k: fill(v, figures) for k, v in (data.get("names") or {}).items()}
    after = [dict(a, text=fill(a["text"], figures)) for a in data.get("after") or []]
    left_html = left_block(w["items"], labels, after, (figures.get("cost.spent") or {}).get("value"), jump_label=jump_label)
    if composed:
        body.append(report_blocks.render(composed, figures, fill, left_html))
    else:
        body.append(f'<div class="two">{first}{left_html}</div>' if first else left_html)
    charts = (error_chart(errors) if errors else "") + (fields_block(fields) if fields else "")
    if charts:
        body.append(f'<div class="two">{charts}</div>')

    recent = [] if data.get("changes") else changes(ws=ws)
    earlier = ""
    if recent[5:15]:
        earlier = (f'<details class="more"><summary>{len(recent[5:15])} earlier changes</summary>'
                   f'<div>{change_list(recent[5:15], names, show_ws=False)}</div></details>')
    if data.get("changes"):
        body.append(written_changes(data["changes"], figures))
    else:
        body.append(f'<section><h2>What changed <span class="m"><a href="/changelog.html">All changes</a></span></h2>{change_list(recent[:5], names, show_ws=False)}{earlier}</section>')

    every = m.get("risks") or []
    shown = [fill(r, figures) for r in data.get("risks") or every[:3]]
    if shown or m.get("finishLine"):
        risks = f'<ul class="risks">{"".join(f"<li>{E(r)}</li>" for r in shown)}</ul>' if shown else ""
        if every and data.get("risks"):
            risks += (f'<details class="more"><summary>All {len(every)} risks in the manager’s report</summary>'
                      f'<ul class="s">{"".join(f"<li>{E(r)}</li>" for r in every)}</ul></details>')
        elif len(every) > 3:
            risks += (f'<details class="more"><summary>All {len(every)} risks in the manager’s report</summary>'
                      f'<ul class="s">{"".join(f"<li>{E(r)}</li>" for r in every)}</ul></details>')
        if m.get("finishLine"):
            risks += f'<details class="more"><summary>Finish line</summary><p class="s">{E(m["finishLine"])}</p></details>'
        body.append(f"<section><h2>Risks</h2>{risks}</section>")

    if not use_tabs:
        if figures:
            body.append(sources_block(figures))
        if figures or found:
            body.append(checks_block(found))
        body.append(f'<p class="m"><a class="act" href="{href(ws)}?full=1">Full manager report: goals, threads, evidence</a></p>')
        return head(w["name"], status, right) + f'<div class="page">{"".join(body)}</div>'

    # V2 tabbed workstream report
    tab_defs = []
    panels = []
    if r_data:
        # Closed pilot: 4 tabs — Retrospective (landing) | Overview | Brief | Work
        tab_defs.append(("retrospective", "Retrospective", ""))
        panels.append(retrospective_panel(r_data, act, w["total"], hidden=False))
        tab_defs.append(("overview", "Overview", "frozen"))
        panels.append(f'<div class="page tab-panel" id="panel-overview" role="tabpanel" aria-labelledby="tab-overview" data-panel="overview" hidden>{"".join(body)}</div>')
    else:
        # Live pilot: 3 tabs — Overview (landing) | Brief | Work
        tab_defs.append(("overview", "Overview", ""))
        panels.append(f'<div class="page tab-panel" id="panel-overview" role="tabpanel" aria-labelledby="tab-overview" data-panel="overview">{"".join(body)}</div>')

    if b_data:
        n_amends = len(b_data.get("amendments") or [])
        am_chip = f"{n_amends} amend." if n_amends else ""
        tab_defs.append(("brief", "Brief", am_chip))
        panels.append(brief_panel(b_data, hidden=True))

    work_chip = f'{w["done"]}/{w["total"]}' + (f' · {n_threads} threads' if n_threads else '')
    tab_defs.append(("work", "Work", work_chip))
    panels.append(work_panel(gov, w, m, data, figures, found, act, hidden=True, r_data=r_data))

    tab_btns = []
    for i, (tid, label, chip) in enumerate(tab_defs):
        sel = "true" if i == 0 else "false"
        tidx = "" if i == 0 else ' tabindex="-1"'
        c_html = f' <span class="tc">{E(chip)}</span>' if chip else ""
        tab_btns.append(f'<button type="button" role="tab" id="tab-{tid}" data-tab="{tid}" aria-controls="panel-{tid}" aria-selected="{sel}"{tidx}>{E(label)}{c_html}</button>')

    if r_data:
        tab_note = r_data.get("tabNote") or "Frozen at close"
    else:
        spent_val = (figures.get("cost.spent") or figures.get("spend.spent") or {}).get("value")
        cap_val = (figures.get("cost.cap") or figures.get("spend.cap") or {}).get("value")
        if spent_val is not None and cap_val:
            tab_note = f"Live · ${spent_val:,.2f} / ${cap_val:,.0f} cap"
        elif spent_val is not None:
            tab_note = f"Live · ${spent_val:,.2f} spent"
        else:
            tab_note = "Live"

    head_wrap = (f'<div class="head-wrap">{head(w["name"], status, right)}'
                 f'<nav class="ws-tabs" role="tablist" aria-label="Workstream report views">'
                 f'{"".join(tab_btns)}<span class="tab-note">{E(tab_note)}</span></nav></div>')
    return head_wrap + "".join(panels)
