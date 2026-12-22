#!/usr/bin/env python3
"""Portfolio report: progress, priorities, pace and resources per workstream. python3 portfolio.py -> portfolio.html
Sources: T3 state DB (threads, runs), git log of fork/main (shipped work), portfolio.json (goals, facts, priorities), quota table from report.html."""
import json, os, re, sqlite3, time, html, datetime as dt, subprocess, collections
from storage import GOV, DB, ROOT, config, threads, LIVE
import maintenance, action_writer
from audit import report_time
from pathlib import Path
maintenance.command(ROOT)
HOME = os.path.expanduser("~")
P = config()
REPO = P.get("repo")
NOW = time.time(); tz = dt.datetime.now().astimezone().tzinfo; E = html.escape
ENV = P["env"]
import urllib.parse as _up
def tl(tid, title): return f"<a href='t3code://threads/{ENV}/{_up.quote(tid, safe='')}' title='Open in T3 Code'>{E(title)} ↗</a>"
def iso(s): return dt.datetime.fromisoformat(s.replace("Z", "+00:00")).timestamp()
def pt(ts, f="%a %-d %b, %-I:%M %p"): return dt.datetime.fromtimestamp(ts, tz).strftime(f) + " PT"
PROV = {"claudeAgent":"Claude Code","codex":"Codex"}
def pkey(prov, model):
    m = (model or "").lower()
    if "neon" in m or "gemini" in m: return "Gemini"
    if "astra" in m or "gpt" in m: return "Codex"
    return "Claude Code"
SHORT = {"claude-sonnet-5-5":"Sonnet","claude-opus-5-5":"Opus","claude-haiku-5-5":"Haiku","gemini-4-neon":"Neon","gpt-6.3-astra":"Astra"}
COL = {"Claude Code":"#f97316","Codex":"#14b8a6","Gemini":"#8b5cf6"}

c = threads()
TH = {}
for tid, title, pl, upd in c.execute("select thread_id,title,payload_json,updated_at from orchestration_v2_projection_threads where deleted_at is null and archived_at is null"):
    j = json.loads(pl); TH[tid] = dict(title=title or "", group=(j.get("group") or {}).get("name") or "", settled=bool(j.get("settledAt")), upd=iso(upd), model=(j.get("modelSelection") or {}).get("model", ""))
def ws_of(t):
    for w in P["workstreams"]:
        if t["group"] and t["group"] in w["groups"]: return w["id"]
    for w in P["workstreams"]:
        if any(re.search(p, t["title"]) for p in w["titles"]): return w["id"]
    return None
for t in TH.values(): t["ws"] = ws_of(t)

D7 = NOW - 7 * 86400; D1 = NOW - 86400
TR = collections.defaultdict(lambda: dict(h7=0.0, last=0, status='', prov='', model=''))
R = collections.defaultdict(lambda: dict(now=0, h24=0.0, h7=0.0, mix=collections.Counter(), last=0, thr24=set()))
since = dt.datetime.fromtimestamp(D7 - 3600, dt.timezone.utc).isoformat().replace("+00:00", "Z")
for tid, st, rq, s0, ct, prov, pl in c.execute("select thread_id,status,requested_at,json_extract(payload_json,'$.startedAt'),completed_at,provider_instance_id,payload_json from orchestration_v2_projection_runs where requested_at > ? or status in ('running','starting','waiting')", (since,)):
    t = TH.get(tid)
    if not t or not t["ws"]: continue
    j = json.loads(pl); model = (j.get("modelSelection") or {}).get("model", "?")
    a, b = iso(s0 or rq), (iso(ct) if ct else NOW)
    r = R[t["ws"]]
    q = TR[tid]; q['h7'] += max(0, b - max(a, D7)) / 3600
    if b >= q['last']: q.update(last=b, status=st, prov=pkey(prov, model), model=SHORT.get(model, model))
    if st in ("running", "starting", "waiting"): r["now"] += 1
    for lo, key in ((D7, "h7"), (D1, "h24")):
        ov = max(0, b - max(a, lo));
        r[key] += ov / 3600
        if key == "h7": r["mix"][(pkey(prov, model), SHORT.get(model, model))] += ov / 3600
    if b > D1: r["thr24"].add(tid)
    r["last"] = max(r["last"], b)
c.close()

# shipped work from git (fork/main, first-parent excluded merges)
try:
    if not REPO or not LIVE: raise ValueError("No live git repository configured")
    subprocess.run(["git", "-C", REPO, "fetch", "-q", "fork", "main"], timeout=60, capture_output=True)
    gl = subprocess.run(["git", "-C", REPO, "log", "fork/main", "--no-merges", "--since=8 days ago", "--format=%at\t%s"], capture_output=True, text=True, timeout=60).stdout.splitlines()
except Exception: gl = []
commits = [(int(l.split("\t")[0]), l.split("\t", 1)[1]) for l in gl if "\t" in l]
def per_day(rx):
    d = [0] * 7
    for ts, s in commits:
        if re.search(rx, s, re.I):
            k = int((NOW - ts) // 86400)
            if k < 7: d[6 - k] += 1
    return d
tot_day = [0] * 7
for ts, s in commits:
    k = int((NOW - ts) // 86400)
    if k < 7: tot_day[6 - k] += 1

def spark(v, w=110, h=26, color="#64748b"):
    m = max(v) or 1; bw = w / len(v)
    return "<svg width='%d' height='%d'>" % (w, h) + "".join(f"<rect x='{i*bw+1:.1f}' y='{h-(x/m*(h-3)):.1f}' width='{bw-2:.1f}' height='{max(x/m*(h-3),1):.1f}' fill='{color if x else 'currentColor'}' opacity='{1 if x else .15}'><title>{x} commit(s), {pt(NOW-(6-i)*86400,'%a %-d %b')}</title></rect>" for i, x in enumerate(v)) + "</svg>"

# Optional compute trace directories
import glob as _g
_m = [x.name[:15] for x in (ROOT / "traces").glob("20*")]
def _ts(n):
    try: return dt.datetime.strptime(n, "%Y%m%d-%H%M%S").replace(tzinfo=tz).timestamp()
    except Exception: return 0
_mt = [_ts(n) for n in _m]
MODAL = (sum(1 for t in _mt if t > NOW - 86400), sum(1 for t in _mt if t > NOW - 7 * 86400))
evw = next((w for w in P["workstreams"] if w.get("showCompute")), None)
if evw: evw["facts"].append(["Sandbox runs, all work", f"{MODAL[0]} in 24 h, {MODAL[1]} in 7 d"])

def _hm(h):
    if h is None: return "?"
    if h < 1: return f"{round(h*60)} min"
    d, r = divmod(round(h), 24)
    return (f"{d} d {r} h" if d else f"{r} h")
MS = {}
for w in P["workstreams"]:
    fn = ROOT / "milestones" / (w["id"] + ".json")
    if os.path.exists(fn):
        try: MS[w["id"]] = json.load(open(fn))
        except Exception: pass
def eta_of(wid):
    m = MS.get(wid)
    if not m: return None
    ms = m.get("milestones", [])
    done = sum(1 for x in ms if x.get("status") == "done"); left = [x for x in ms if x.get("status") != "done"]
    unk = [x for x in left if x.get("estHoursLeft") is None]
    tot = sum(x["estHoursLeft"] for x in left if x.get("estHoursLeft") is not None)
    return dict(done=done, n=len(ms), left=left, unk=len(unk), hours=tot, finish=m.get("finishLine", ""), upd=m.get("updated", ""))

# Optional queue throughput by unique item in a commit subject
ing = next((w for w in P["workstreams"] if "queuePattern" in w), None)
seen_pools = {}
for ts, sj in commits:
    m = re.search(ing["queuePattern"], sj) if ing else None
    if m: seen_pools[m.group(1)] = max(seen_pools.get(m.group(1), 0), ts)
pd_ = [0] * 7
for ts in seen_pools.values():
    k = int((NOW - ts) // 86400)
    if k < 7: pd_[6 - k] += 1
pools_week = sum(pd_); rate = pools_week / 7
eta = f"~{ing['queue_left']/rate:.0f} days at {rate:.1f} items/day" if rate > 0 else "no item landed in 7 days"

def state_of(w, r, ths):
    if w.get("snoozedUntil"): return "snooze", "snoozed to " + w["snoozedUntil"]
    live = [t for t in ths if not t["settled"]]
    if r["now"]: return "run", f"{r['now']} running"
    if r["last"] and NOW - r["last"] < 6 * 3600: return "idle", "idle < 6 h"
    if live: return "stall", f"{len(live)} open, quiet {int((NOW - max(t['upd'] for t in live))/3600)} h"
    return "done", "no open threads"
ICON = {"snooze":("#8a8f98","☾"),"run":("#16a34a","●"),"idle":("#a3a3a3","❚❚"),"stall":("#ef4444","▲"),"done":("#16a34a","✓")}

def brief_of(w):
    e = eta_of(w['id'])
    if not e: return w['brief'] + ' · no estimate'
    return f"{e['done']}/{e['n']} done · ~{_hm(e['hours'])} left" + (f" (+{e['unk']} unsized)" if e['unk'] else "")
rows = [] if P["workstreams"] else ["<tr><td colspan=7>No workstreams configured. Import a local definition with storage.py.</td></tr>"]; details = []; maxh = max([R[w["id"]]["h7"] for w in P["workstreams"]] + [1])
for w in sorted(P["workstreams"], key=lambda w: w["priority"]):
    ths = [t for t in TH.values() if t["ws"] == w["id"]]; r = R[w["id"]]
    s, label = state_of(w, r, ths); col, ic = ICON[s]
    mix = "".join(f"<span style='display:inline-block;width:{max(2,x/maxh*140):.0f}px;height:10px;background:{COL[p]};margin-right:1px' title='{p} {m}: {x:.1f} run-h this week'></span>" for (p, m), x in sorted(r["mix"].items(), key=lambda kv: -kv[1]) if x > .05)
    modelsnow = ", ".join(f"{m}" for (p, m), x in sorted(r["mix"].items(), key=lambda kv: -kv[1])[:3])
    commits_w = pd_ if w is ing else per_day(w["git"]); facts = "".join(f"<div><span class='dim'>{E(k)}:</span> {E(v)}</div>" for k, v in w["facts"])
    if w is ing: facts += f"<div><span class='dim'>Pace:</span> {sum(pd_)} items landed in 7 d · calendar pace {E(eta)}; manager's estimate counts active hours only</div>"
    mgl = ', '.join(tl(i, n) for n, i in w['managers']) or 'none yet'
    chg = "" if w["priority"] == w["proposed"] else f"<span class='chg' title='Proposed by the governor: see the notes below'>→ {w['proposed']}</span>"
    details.append(f"<div class='card'><b><a href='ws-{w['id']}.html'>{E(w['name'])}</a></b>{facts or '<div class=dim>No tracked metric yet.</div>'}</div>")
    rows.append(f"""<tr><td class='num'><b>{w['priority']}</b> {chg}</td><td style='color:{col}' title='{E(label)}'><b>{ic}</b><div class='dim' style='font-size:11px;color:inherit'>{E(label)}</div></td>
<td style='min-width:260px'><b><a href='ws-{w['id']}.html'>{E(w['name'])}</a></b><div class='dim'>{E(w['goal'])}</div><div class='dim'>Managers: {mgl}</div></td>
<td style='font-size:13px'>{E(brief_of(w))}</td>
<td title='Commits on fork/main per day, last 7 days, matched by subject'>{spark(commits_w, color=col if s!='done' else '#64748b')}<div class='dim'>{sum(commits_w)} this week</div></td>
<td class='num' title='Run-hours of agent threads this week / last 24 h'>{r['h7']:.0f} h<div class='dim'>{r['h24']:.1f} h today</div></td>
<td>{mix}<div class='dim'>{E(modelsnow)}</div></td></tr>""")

other = [t for t in TH.values() if t["ws"] is None and not t["settled"] and t["upd"] > D1]
unmapped = "".join(f"<li>{E(t['title'])[:80]} <span class='dim'>({E(SHORT.get(t['model'], t['model']))})</span></li>" for t in sorted(other, key=lambda t: -t["upd"])[:8])

try: quota = re.search(r"<h2>1\. Are we on budget\?</h2>(.*?)<p class='sub'>", open(f"{GOV}/report.html").read(), re.S).group(1)
except Exception: quota = "<p>Run report.py to refresh.</p>"
notes = open(f"{GOV}/portfolio-notes.html").read() if os.path.exists(f"{GOV}/portfolio-notes.html") else "<h2>Governor's read</h2>"

INTRO = "<link rel=stylesheet href=style.css>"
STATUSTXT = {"running":"running","starting":"running","waiting":"waiting","completed":"idle","failed":"failed","interrupted":"interrupted","cancelled":"cancelled"}

DIRS = {"up": ("▲", "#4cb782"), "down": ("▼", "#eb5757"), "hold": ("■", "#8a8f98"), "": ("•", "#8a8f98")}
WSN = {w["id"]: w["name"] for w in P["workstreams"]}
def local_decisions():
    if not (Path(GOV) / "decisions.md").exists(): return
    have = {r[0][:80] for r in _db.execute("select summary from actions")}
    for l in open(f"{GOV}/decisions.md"):
        m = re.match(r"- (\d{1,2}:\d\d) (AM|PM) PT · (.*)", l.strip())
        if not m or m.group(3).startswith("["): continue
        if m.group(3)[:80] in have: continue
        t = dt.datetime.strptime(f"{dt.datetime.now(tz).date()} {m.group(1)} {m.group(2)}", "%Y-%m-%d %I:%M %p").replace(tzinfo=tz)
        if t.timestamp() > NOW + 60: t -= dt.timedelta(days=1)
        _db.execute("insert into actions values (?,?,?,?,?,?,?)", (int(t.timestamp()), "wake" if "wake" in m.group(3) else "note", P.get("changelogStream", "all"), m.group(3)[:600], "", "", "governor"))
    _db.commit()
def action_rows(limit=None, ws=None):
    q = "select ts, kind, ws, summary, reason, dir, by from actions" + (" where ws=?" if ws else "") + " order by ts desc" + (f" limit {limit}" if limit else "")
    return _db.execute(q, (ws,) if ws else ()).fetchall()
def action_html(rows_):
    out = []; day = None
    for ts, kind, wid, summ, why, d, by in rows_:
        dd = dt.datetime.fromtimestamp(ts, tz); k = dd.strftime("%A %-d %B")
        if k != day: out.append(f"<h2>{k}</h2>"); day = k
        ar, col = DIRS.get(d or "", DIRS[""])
        who = "You decided" if by == "owner" else "I decided"
        link = f"<a href='ws-{wid}.html'>{E(WSN.get(wid, wid))}</a>" if wid in WSN else E(wid)
        short = summ if len(summ) <= 240 else summ[:237] + '…'
        out.append(f"<div class='act'><span class='at'>{dd.strftime('%-I:%M %p')} PT</span><span class='ar' style='color:{col}'>{ar}</span><div><div title='{E(summ)}'>{E(short)}</div><div class='dim'>{link} · {E(kind)} · {who}" + (f" · {E(why)}" if why else "") + "</div></div></div>")
    return "".join(out) or "<p class='dim'>Nothing logged yet.</p>"
AUTONOMY = ""
def ops_extra(wid):
    if wid != P.get("changelogStream"): return ""
    return "<h2>Recent decisions</h2>" + AUTONOMY + action_html(action_rows(8)) + "<p><a class='btn' href='changelog.html'>Full changelog</a></p>"
def report_label(value):
    try:
        return report_time(value).strftime("%Y-%m-%d %-I:%M %p PT")
    except (ValueError, TypeError):
        return "time unavailable"

def ms_html(wid):
    e = eta_of(wid); m = MS.get(wid)
    if not e: return "<p class=dim>No milestone estimates yet.</p>"
    rows_ = "".join(f"<tr><td>{E(str(x.get('name','')))}</td><td>{E(x.get('status',''))}</td><td class='num'>{'-' if x.get('status')=='done' else ('?' if x.get('estHoursLeft') is None else _hm(x['estHoursLeft']))}</td><td class='dim'>{E(str(x.get('basis','')))}</td></tr>" for x in m['milestones'])
    return f"<p><b>Finish line:</b> {E(e['finish'])}</p><p><b>{e['done']} of {e['n']} milestones done · about {_hm(e['hours'])} to finish</b> at current staffing" + (f" (+{e['unk']} milestone(s) with no estimate yet)" if e['unk'] else "") + f". Updated {E(report_label(e['upd']))} by the manager thread.</p><table><tr><th>Milestone</th><th>Status</th><th class='num'>Est. left</th><th>Basis</th></tr>{rows_}</table>"
RUBRIC_LEVELS = [(0,"Listed"),(4,"Tracked"),(7,"Measured"),(10,"Decision-ready"),(12,"Auditable")]
def rubric(w, r, commits_w):
    m = MS.get(w["id"]) or {}; ms_ = m.get("milestones", []); e = eta_of(w["id"])
    open_ms = [x for x in ms_ if x.get("status") != "done"]
    fresh = False
    if m.get("updated"):
        try:
            u = report_time(m["updated"]).timestamp(); fresh = NOW - u < 6 * 3600
        except Exception: fresh = False
    ntr = _db.execute("select count(*) from snapshots where ws=? and eta_hours is not null", (w["id"],)).fetchone()[0]
    items = [
     ("Goal in one sentence", bool(w.get("goal")), "Add a goal"),
     ("Manager thread linked", bool(w["managers"]), "Assign a manager thread"),
     ("Priority confirmed by owner", w["priority"] <= 3, "Owner to confirm the rank"),
     ("Finish line defined", bool(m.get("finishLine")), "Manager to write the finish line"),
     ("Milestones listed with status", len(ms_) >= 3, "Manager to list milestones"),
     ("Open milestones sized, with basis", bool(ms_) and all(x.get("estHoursLeft") is not None and x.get("basis") for x in open_ms), "Size every open milestone from a measured slice"),
     ("Estimate updated in the last 6 h", fresh, "Manager to refresh the milestone file"),
     ("Unit stated (active h or calendar)", bool(m.get("unit")) , "Add \"unit\" to the milestone file"),
     ("Throughput signal", sum(commits_w) > 0 or any(x.get("status") == "done" for x in ms_), "No shipped work or finished milestones yet"),
     ("Resources shown", r["h7"] > 0 or r["now"] > 0, "No agent time this week"),
     ("Risks and decisions called out", ("risks" in m) and ("decisions" in m), "Add \"risks\" and \"decisions\" (empty list = none)"),
     ("Evidence links and a trend", bool(m.get("links")) and ntr >= 2, "Add \"links\" and keep refreshing for a trend")]
    score = sum(1 for _, ok, _h in items if ok)
    lvl = max(i for i, (th, _n) in enumerate(RUBRIC_LEVELS) if score >= th) + 1
    return score, lvl, RUBRIC_LEVELS[lvl - 1][1], items
def rubric_html(w, r, cw):
    sc, lv, nm, items = rubric(w, r, cw)
    rows_ = "".join(f"<tr><td style='width:22px'>{'✓' if ok else '○'}</td><td>{E(n)}</td><td class='dim'>{'' if ok else E(h)}</td></tr>" for n, ok, h in items)
    return f"<h2>Report quality</h2><p><b>Level {lv}, {nm}</b> · {sc} of 12. </p><table>{rows_}</table>"
def risks_html(wid):
    m = MS.get(wid) or {}
    out = ""
    for key, title in (("risks", "Risks"), ("decisions", "Decisions needed from you")):
        v = m.get(key)
        if v is None: continue
        out += f"<h2>{title}</h2>" + ("<ul>" + "".join(f"<li>{E(str(x))}</li>" for x in v) + "</ul>" if v else "<p class='dim'>None.</p>")
    if m.get("links"): out += "<h2>Evidence</h2><ul>" + "".join(f"<li>{E(str(x))}</li>" for x in m["links"]) + "</ul>"
    return out
def ws_page(w, r, ths, commits_w, s, label, facts):
    mg = "".join(f"<li>{tl(i, n)}</li>" for n, i in w["managers"]) or "<li class='dim'>No manager thread yet. Proposal: assign one.</li>"
    open_t = sorted([(tid, t) for tid, t in TH.items() if t["ws"] == w["id"] and not t["settled"]], key=lambda x: -TR[x[0]]["last"])
    done_t = sorted([(tid, t) for tid, t in TH.items() if t["ws"] == w["id"] and t["settled"] and TR[tid]["last"] > D7], key=lambda x: -TR[x[0]]["last"])
    def trow(tid, t):
        q = TR[tid]; age = (NOW - q["last"]) / 3600 if q["last"] else None
        return f"<tr><td>{tl(tid, t['title'][:90])}</td><td>{E(q['prov'] or '-')} · {E(q['model'] or '-')}</td><td>{E(STATUSTXT.get(q['status'], q['status'] or '-'))}</td><td class='num'>{q['h7']:.1f} h</td><td class='num'>{'-' if age is None else (f'{age:.0f} h ago' if age >= 1 else 'now')}</td></tr>"
    ot = "".join(trow(*x) for x in open_t) or "<tr><td colspan=5 class='dim'>No open threads.</td></tr>"
    dt_ = "".join(trow(*x) for x in done_t[:15]) or "<tr><td colspan=5 class='dim'>None settled in the last 7 days.</td></tr>"
    rx = w["git"]; subj = [(ts, sj) for ts, sj in commits if re.search(rx, sj, re.I)]
    subj.sort(reverse=True)
    cl = "".join(f"<li><span class='dim'>{pt(ts,'%a %-I:%M %p')}</span> {E(sj[:120])}</li>" for ts, sj in subj[:30]) or "<li class='dim'>No matching commits in 8 days.</li>"
    mix = ", ".join(f"{p} {m} {x:.0f} h" for (p, m), x in sorted(r["mix"].items(), key=lambda kv: -kv[1]) if x >= 1) or "none"
    col, ic = ICON[s]
    _e = eta_of(w['id']); eta_txt = (f"{_e['done']}/{_e['n']} done · ~{_hm(_e['hours'])} left" if _e else "No finish estimate yet")
    mbtns = "".join(f"<a class='btn{' pri' if i == 0 else ''}' href='t3code://threads/{ENV}/{_up.quote(tid, safe='')}' title='Open in T3 Code'>{'Open ' if i == 0 else ''}{E(n)} ↗</a>" for i, (n, tid) in enumerate(w['managers'])) or "<span class='dim'>No manager thread yet</span>"
    return f"""<!doctype html><html><head><meta charset=utf-8><title>{E(w['name'])} · Portfolio</title><style>{css}</style></head><body>
<header class='wsh'>
<div class='wsh-top'><h1>{E(w['name'])}</h1><div class='wsh-btns'>{mbtns}</div></div>
<div class='wsh-chips'><span class='chip'>Priority {w['priority']}{' · set by you' if w['priority']<=3 else ''}</span><span class='chip' style='color:{col}'>{ic} {E(label)}</span><span class='chip'>{E(eta_txt)}</span><span class='chip' title='Report completeness, see the Report quality section'>Report L{rubric(w, r, commits_w)[1]} · {rubric(w, r, commits_w)[2]}</span><span class='chip'>{r['h7']:.0f} agent-h this week · {r['h24']:.1f} today</span><span class='chip dim'>{pt(NOW)}</span></div>
</header>
<h2>Goal</h2><p>{E(w['goal'])}</p><p class='dim'>Priority basis: {'set by the owner' if w['priority']<=3 else 'inferred, awaiting owner'}.</p>
<h2>Manager threads</h2><ul>{mg}</ul>
<h2>Finish line and estimate</h2>{ms_html(w['id'])}{eta_trend(w['id'])}
{risks_html(w['id'])}{ops_extra(w['id'])}
<h2>Progress</h2><div>{facts or "<span class='dim'>No tracked metric yet.</span>"}</div>
<h2>Shipped (commits to fork/main, 7 days)</h2><div>{spark(commits_w, w=220, h=40)}</div><div class='dim'>{sum(commits_w)} matching commits. Matching is by commit subject, so treat it as a rough pace signal.</div>
<h2>Open threads</h2><table><tr><th>Thread</th><th>Provider · model</th><th>Status</th><th class='num'>Run time 7 d</th><th class='num'>Last active</th></tr>{ot}</table>
<h2>Settled this week</h2><table><tr><th>Thread</th><th>Provider · model</th><th>Status</th><th class='num'>Run time 7 d</th><th class='num'>Last active</th></tr>{dt_}</table>
<h2>Resources this week</h2><p>{E(mix)}</p><p class='sub'>Run time counts hours a thread was running, waiting included: effort, not cost. Quota cost is in the <a href='report.html'>pace report</a>.</p>
{rubric_html(w, r, commits_w)}
<h2>Recent commits</h2><ul style='font-size:13px'>{cl}</ul>
</body></html>"""
css = """:root{color-scheme:light dark}body{font:15px/1.45 -apple-system,system-ui,sans-serif;max-width:1200px;margin:24px auto;padding:0 16px}
h1{margin:0}h2{margin:28px 0 8px;font-size:18px}.sub{opacity:.7;font-size:13px}.dim{opacity:.65;font-size:12px}
table{border-collapse:collapse;width:100%}th,td{text-align:left;padding:8px 10px;border-bottom:1px solid rgba(128,128,128,.25);vertical-align:top}th{font-size:12px;opacity:.7;font-weight:600}
td.num{text-align:right;white-space:nowrap}.chg{color:#f59e0b;font-weight:700;font-size:12px}.card{border:1px solid rgba(128,128,128,.3);border-radius:8px;padding:10px 14px;margin:8px 0}"""
BUD = json.loads((Path(GOV) / "budget.json").read_text()) if (Path(GOV) / "budget.json").exists() else {}
PN = {"claude_code":"Claude Code","codex":"Codex","gemini":"Gemini","claude_gpt_agy":"Claude/GPT (agy)"}
_pol = "".join(f"<tr><td><b>{E(PN[k])}</b></td><td>" + (f"<span class='chip'>Paused until {E(BUD['holdUntil'])}</span> " if k in BUD.get('hold', []) else "") + f"{E(v)}</td></tr>" for k, v in BUD.get("policy", {}).items())
policy_html = f"<h3 style='font-size:13px;margin:14px 0 6px'>Provider policy</h3><table>{_pol}</table>" + (f"<p class='sub'>After the pause: {E(BUD.get('afterHold',''))}</p>" if BUD.get("hold") else "")
compute_html = f"<h3 style='font-size:13px;margin:18px 0 6px'>Compute (Modal sandboxes)</h3><table><tr><th>Window</th><th class='num'>Runs</th></tr><tr><td>Last 24 h</td><td class='num'>{MODAL[0]}</td></tr><tr><td>Last 7 days</td><td class='num'>{MODAL[1]}</td></tr></table><p class='sub'>Separate from provider quota. Counts all trace directories, regardless of workstream.</p>"
doc = f"""<!doctype html><html><head><meta charset=utf-8><title>Portfolio</title><style>{css}</style></head><body>
<h1>Overview</h1><div class='sub'>{pt(NOW)} · priorities as of {E(P['asOf'])}, top three set by you · <a href='report.html'>quota and pace</a></div>
<h2>1. Workstreams: priority, progress, pace, resources</h2>
<table><tr><th class='num'>Priority</th><th>State</th><th>Workstream and goal</th><th>Progress</th><th>Shipped / day (7 d)</th><th class='num'>Agent time</th><th>Providers · models (7 d)</th></tr>{''.join(rows)}</table>
<p class='sub'>Overall: {sum(tot_day)} commits to fork/main in 7 days, {tot_day[-1]} in the last day. <b>State:</b> ● running now, ❚❚ idle under 6 h, ▲ open threads gone quiet, ✓ nothing open. <b>Priority</b> is the owner's current order; an amber arrow shows what the governor proposes. <b>Agent time</b> counts hours a thread was running (waiting included), a proxy for effort, not cost; the quota table below converts load to cost. Shipped per day counts commit subjects matching each workstream, so it is a rough pace signal.</p>
<h2>2. Progress detail</h2>{''.join(details)}
{notes}
<h2>3. Resources</h2>{policy_html}<h3 style='font-size:13px;margin:18px 0 6px'>Provider quota</h3><table>{quota}</table>{compute_html}
<p class='sub'>Method and per-thread detail: <a href='report.html'>pace report</a>.</p>
{('<h2>4. Active threads outside any workstream</h2><ul>'+unmapped+'</ul>') if unmapped else ''}
</body></html>"""
import sqlite3 as _sq
DBP = DB
os.makedirs(os.path.dirname(DBP), exist_ok=True)
_db = _sq.connect(DBP)
_db.executescript("""create table if not exists snapshots(ts integer, ws text, priority integer, state text, running integer, open_threads integer, run_h24 real, run_h7 real, commits7 integer, done integer, total integer, eta_hours real);
create table if not exists milestones(ws text, id text, name text, status text, est_hours real, basis text, updated text, primary key(ws,id));
create table if not exists milestones_history(ws text, id text, name text, status text, est_hours real, basis text, updated text, removed_ts integer);
create index if not exists snap_ws on snapshots(ws, ts);""")
def _snapshot():
    _db.execute("delete from snapshots where ts=?", (int(NOW),))
    # Stage the next set so replacements do not appear as removals in history.
    _db.execute("create temp table next_milestones as select * from milestones where 0")
    _db.execute("create unique index next_key on next_milestones(ws, id)")
    for w in P["workstreams"]:
        ths = [t for t in TH.values() if t["ws"] == w["id"]]; r = R[w["id"]]; st_, lb = state_of(w, r, ths)
        e = eta_of(w["id"]); cw = pd_ if w is ing else per_day(w["git"])
        _db.execute("insert into snapshots values (?,?,?,?,?,?,?,?,?,?,?,?)", (int(NOW), w["id"], w["priority"], st_, r["now"], sum(1 for t in ths if not t["settled"]), r["h24"], r["h7"], sum(cw), e["done"] if e else None, e["n"] if e else None, e["hours"] if e else None))
        if e:
            for x in MS[w["id"]]["milestones"]:
                _db.execute("insert into next_milestones values (?,?,?,?,?,?,?)", (w["id"], str(x.get("id", x.get("name"))), x.get("name"), x.get("status"), x.get("estHoursLeft"), x.get("basis"), e["upd"]))
        else:
            # A missing or unreadable report does not confirm any removals.
            _db.execute("insert into next_milestones select * from milestones where ws=?", (w["id"],))
    _db.execute("""insert into milestones_history
        select m.*, ? from milestones m
        where not exists (select 1 from next_milestones n where n.ws=m.ws and n.id=m.id)""",
        (int(NOW),))
    _db.execute("delete from milestones")
    _db.execute("insert into milestones select * from next_milestones")
    _db.commit()
_snapshot()
with action_writer.writer() as enabled:
    if enabled:
        action_writer.collect(P.get("changelogStream", "all"))
    else:
        local_decisions()
def eta_trend(wid):
    rows_ = _db.execute("select ts, eta_hours from snapshots where ws=? and eta_hours is not null order by ts desc limit 24", (wid,)).fetchall()[::-1]
    if len(rows_) < 2: return ""
    v = [x[1] for x in rows_]; mx = max(v) or 1
    pts = " ".join(f"{i*6:.0f},{26-(x/mx*22):.1f}" for i, x in enumerate(v))
    return f"<p class='dim'>Estimate over the last {len(v)} readings (now {_hm(v[-1])}, earliest {_hm(v[0])}):</p><svg width='{len(v)*6}' height='28'><polyline fill='none' stroke='#3b82f6' stroke-width='1.5' points='{pts}'/></svg>"
for w in P["workstreams"]:
    ths = [t for t in TH.values() if t["ws"] == w["id"]]; r = R[w["id"]]; st_, lb = state_of(w, r, ths)
    cw = pd_ if w is ing else per_day(w["git"])
    fx = "".join(f"<div><span class='dim'>{E(k)}:</span> {E(v)}</div>" for k, v in w["facts"])
    if w is ing: fx += f"<div><span class='dim'>Pace:</span> {sum(pd_)} items landed in 7 d · calendar pace {E(eta)}; manager's estimate counts active hours only</div>"
    open(f"{GOV}/ws-{w['id']}.html", "w").write(ws_page(w, r, ths, cw, st_, lb, fx))
_n = lambda k: _db.execute("select count(*) from actions where ts > ? and dir=?", (int(NOW) - 86400, k)).fetchone()[0]
chg = f"""<!doctype html><html><head><meta charset=utf-8><title>Changelog · Portfolio</title><style>{css}.act{{display:flex;gap:12px;padding:8px 0;border-bottom:1px solid var(--line)}}.at{{width:88px;flex:none;color:var(--mut);font-size:12px;padding-top:1px}}.ar{{width:14px;flex:none;font-size:11px;padding-top:3px}}</style></head><body>
<header class='wsh'><div class='wsh-top'><h1>Changelog</h1></div><div class='wsh-chips'><span class='chip'>Last 24 h: ▲ {_n('up')} dialed up · ▼ {_n('down')} dialed down · ■ {_n('hold')} held</span><span class='chip dim'>{pt(NOW)}</span></div></header>
{AUTONOMY}{action_html(action_rows())}</body></html>"""
open(f"{GOV}/changelog.html", "w").write(chg)
open(f"{GOV}/portfolio.html", "w").write(doc); print(f"{GOV}/portfolio.html", len(doc))
