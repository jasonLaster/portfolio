#!/usr/bin/env python3
"""Simplified pace report.
One table per question: (1) is each provider on budget, (2) which kinds of work use the most, in % of that provider's weekly quota per hour.
Usage: python3 report.py [hours=6] -> report.html next to this file.

Method (estimates, stated on the page):
- budget  = the burn that would leave exactly the reserve at the provider's reset: (left - reserve) / hours to reset.
- usage per group = activity x calibration. Activity is fresh tokens (Claude Code, Codex) or running time (Antigravity, which has no
  token counts). Calibration = % of the weekly quota used so far / activity since the week started."""
import json, os, re, glob, sqlite3, sys, time, html, datetime as dt, subprocess, collections

HOME = os.path.expanduser("~")
from storage import ROOT, GOV, CODE, LIVE, config, threads
import maintenance
maintenance.command(ROOT)
HOURS = int(sys.argv[1]) if len(sys.argv) > 1 else 6
NOW = time.time()
START = NOW - HOURS * 3600
tz = dt.datetime.now().astimezone().tzinfo
E = html.escape

def pt(ts, fmt="%-I:%M %p"): return dt.datetime.fromtimestamp(ts, tz).strftime(fmt) + " PT"
def iso(s): return dt.datetime.fromisoformat(s.replace("Z", "+00:00")).timestamp()

# ---------------------------------------------------------------- quotas
# launchd omits Homebrew, which provides the optional agy quota reader.
os.environ["PATH"] = os.environ.get("PATH", os.defpath) + ":/opt/homebrew/bin:/usr/local/bin"
subprocess.run([sys.executable, str(CODE / "pace.py")], **maintenance.child_options(), capture_output=True, timeout=120, check=True)
hist = [json.loads(l) for l in open(f"{GOV}/history.jsonl") if l.strip()]
cur = hist[-1]
RES = {"gemini": 3, "claude_gpt_agy": 2, "codex": 2, "claude_code": 2}
NAMES = {"claude_code": "Claude Code", "codex": "Codex", "gemini": "Gemini (agy)", "claude_gpt_agy": "Claude/GPT (agy)"}
Q = {}
for p in NAMES:
    s = cur.get(p)
    if not s: continue
    H = max((s["reset"] - NOW) / 3600, 0.01)
    pts = [(h["t"], h[p]["remaining"]) for h in hist if p in h and h[p].get("reset") == s["reset"]]
    Q[p] = dict(left=s["remaining"], H=H, reset=s["reset"], wstart=s["reset"] - 7 * 86400, pts=pts,
                weekleft=100 * H / 168, budget=(s["remaining"] - RES[p]) / H)

def measured_burn(p, hrs=1.0):
    pts = [x for x in Q[p]["pts"] if x[0] >= NOW - hrs * 3600]
    if len(pts) < 3: pts = Q[p]["pts"][-3:]
    if len(pts) < 2 or pts[-1][0] - pts[0][0] < 600: return None
    n = len(pts); mx = sum(x[0] for x in pts) / n; my = sum(x[1] for x in pts) / n
    den = sum((x[0] - mx) ** 2 for x in pts)
    if den == 0: return None
    return max(-sum((x[0] - mx) * (x[1] - my) for x in pts) / den * 3600, 0.0)   # points per hour, trend line

# ---------------------------------------------------------------- threads
c = threads()
TH = {}
for tid, title, payload in c.execute("select thread_id,title,payload_json from orchestration_v2_projection_threads where deleted_at is null"):
    pl = json.loads(payload)
    TH[tid] = dict(title=title, wt=pl.get("worktreePath") or "", sel=pl.get("modelSelection") or {}, grp=(pl.get("group") or {}).get("name"), settled=bool(pl.get("settledAt")))
wtkey = {re.sub(r"[^A-Za-z0-9]", "-", t["wt"]): tid for tid, t in TH.items() if t["wt"]}

streams = config()["workstreams"]
def group_of(name):
    for w in streams:
        if any(re.search(pattern, name or "") for pattern in w["titles"]):
            return w["name"]
    return "Other"

def short_model(m):
    m = m or "?"
    for pat, out in (("sonnet-5-5", "Son5.5"), ("opus-5-5", "Opus5.5"), ("haiku-5-5", "Haiku5.5"), ("fable", "Fable"), ("gemini-4-neon", "Neon"), ("astra", "Astra"), ("gpt-6.3", "Astra")):
        if pat in m: return out
    return m.split("-")[-1][:8]
def short_eff(sel):
    o = sel.get("options")
    d = {x.get("id"): x.get("value") for x in o} if isinstance(o, list) else {}
    v = d.get("effort") or d.get("thought_level") or d.get("reasoningEffort")
    return {"low": "L", "medium": "M", "high": "H", "xhigh": "XH", "max": "Mx"}.get(v, "") if v else ""

def prov_key(prov, model):
    if prov == "claudeAgent": return "claude_code"
    if prov == "codex": return "codex"
    if prov == "antigravity": return "gemini" if "gemini" in (model or "") else "claude_gpt_agy"
    return None

# activity events: (provider, group, ts, amount)  (amount = tokens, or seconds for agy)
ev = []
ev2 = []   # (provider, group, ts, amount, thread/checkout name) for the expandable detail
LAST = {}
meta = collections.defaultdict(lambda: dict(models=set(), efforts=set(), threads=set(), now=0))

# agy (and per-group model/effort/now) from T3 runs
earliest_agy = min((Q[p]["wstart"] for p in ("gemini", "claude_gpt_agy") if p in Q), default=START)
since = dt.datetime.fromtimestamp(min(earliest_agy, START, NOW - 7 * 86400) - 3600, dt.timezone.utc).isoformat().replace("+00:00", "Z")
for tid, status, rq, st, ct, prov, payload in c.execute(
        "select thread_id,status,requested_at,json_extract(payload_json,'$.startedAt'),completed_at,provider_instance_id,payload_json from orchestration_v2_projection_runs where requested_at > ? or status in ('running','starting','waiting')", (since,)):
    try: pl = json.loads(payload)
    except Exception: continue
    model = (pl.get("modelSelection") or {}).get("model", "?")
    pk = prov_key(prov, model)
    if not pk: continue
    a, b = iso(st or rq), (iso(ct) if ct else NOW)
    g = group_of(TH.get(tid, {}).get("title", ""))
    m = meta[(g, pk)]
    if b > START:
        m["models"].add(short_model(model)); m["threads"].add(tid)
        sel = (pl.get("modelSelection") or {})
        e = short_eff(sel)
        if e: m["efforts"].add(e)
    if status in ("running", "starting", "waiting"): m["now"] += 1
    if tid not in LAST or b > LAST[tid][0]: LAST[tid] = (b, status)
    if pk in ("gemini", "claude_gpt_agy"):
        t = a
        while t < b:   # split into 10-minute slices so hourly buckets are right
            e2 = min(b, t + 600)
            ev.append((pk, g, t, e2 - t)); ev2.append((pk, g, t, e2 - t, TH.get(tid, {}).get('title', '?'))); t = e2
running_now = {(g, pk): m["now"] for (g, pk), m in meta.items()}
c.close()

# Claude Code tokens
seen = set()
cc_since = NOW - 7 * 86400
for f in (glob.glob(f"{HOME}/.claude/projects/*/**/*.jsonl", recursive=True) if LIVE else []):
    try:
        if os.path.getmtime(f) < cc_since: continue
    except OSError: continue
    proj = f.split("/.claude/projects/")[1].split("/")[0]
    tid = wtkey.get(proj)
    name = TH[tid]["title"] if tid else proj
    g = group_of(name)
    with open(f, errors="ignore") as fh:
        for line in fh:
            if '"usage"' not in line: continue
            try: o = json.loads(line)
            except Exception: continue
            m = o.get("message") or {}; u = m.get("usage")
            if not u or not o.get("timestamp"): continue
            key = (m.get("id"), o.get("requestId"))
            if key[0] and key in seen: continue
            seen.add(key)
            ts = iso(o["timestamp"])
            if ts < cc_since or ts > NOW: continue
            _a = u.get("input_tokens", 0) + u.get("output_tokens", 0) + u.get("cache_creation_input_tokens", 0)
            ev.append(("claude_code", g, ts, _a)); ev2.append(("claude_code", g, ts, _a, name))

# Codex tokens
cx_since = NOW - 7 * 86400
for f in (glob.glob(f"{HOME}/.codex/sessions/*/*/*/*.jsonl") if LIVE else []):
    if os.path.getmtime(f) < cx_since: continue
    cwd, prev = "", None
    with open(f, errors="ignore") as fh:
        for line in fh:
            if '"session_meta"' in line and not cwd:
                try: cwd = json.loads(line)["payload"].get("cwd", "")
                except Exception: pass
            if '"token_count"' not in line: continue
            try: o = json.loads(line)
            except Exception: continue
            info = (o.get("payload") or {}).get("info")
            if not info: continue
            tu = info["total_token_usage"]
            tot = tu["input_tokens"] - tu["cached_input_tokens"] + tu["output_tokens"]
            ts = iso(o["timestamp"])
            if prev is not None and cx_since <= ts <= NOW and tot > prev:
                tid = wtkey.get(re.sub(r"[^A-Za-z0-9]", "-", cwd))
                g = group_of(TH[tid]["title"] if tid else cwd.rstrip("/").split("/")[-1])
                ev.append(("codex", g, ts, tot - prev)); ev2.append(("codex", g, ts, tot - prev, TH[tid]["title"] if tid else cwd.rstrip("/").split("/")[-1]))
            prev = tot

# calibration: % of weekly quota per unit of activity
total = collections.defaultdict(float)
for pk, g, ts, amt in ev:
    if pk in Q and ts >= Q[pk]["wstart"]: total[pk] += amt
coef = {}
for p in Q:
    used = 100 - Q[p]["left"]
    coef[p] = used / total[p] if total[p] > 0 and used > 0 else 0.0
for p in ("gemini", "claude_gpt_agy"):
    if p not in Q or len(Q[p]["pts"]) < 2: continue
    drop = Q[p]["pts"][0][1] - Q[p]["pts"][-1][1]
    secs = sum(a for pk, g, ts, a in ev if pk == p and ts >= Q[p]["pts"][0][0])
    if drop >= 2.0 and secs > 0: coef[p] = drop / secs
UNIT = {"claude_code": "tokens", "codex": "tokens", "gemini": "run-seconds", "claude_gpt_agy": "run-seconds"}

def series(pk, g=None, step=3600, n=HOURS, end=NOW):
    arr = [0.0] * n
    for p2, g2, ts, amt in ev:
        if p2 != pk or (g is not None and g2 != g): continue
        i = int((ts - (end - n * step)) // step)
        if 0 <= i < n: arr[i] += amt
    return [x * coef[pk] * (3600 / step) for x in arr]   # %/h

# ---------------------------------------------------------------- top table
def spark(vals, budget, w=300, h=44, step=900):
    """Burn over the window (% of weekly quota per hour, 45-min smoothing). Dashed = budget. Hover a slice for its value."""
    if not vals or max(vals) == 0 and budget == 0: return ""
    top = max(max(vals), budget * 1.6, 1e-6)
    n = len(vals)
    xs = lambda i: 4 + i * (w - 8) / max(n - 1, 1)
    ys = lambda v: h - 4 - (min(v, top) / top) * (h - 8)
    pts = " ".join(f"{xs(i):.1f},{ys(v):.1f}" for i, v in enumerate(vals))
    col = "#ef4444" if vals[-1] > budget * 1.2 else "#22c55e" if vals[-1] >= budget * 0.8 else "#3b82f6"
    cw = (w - 8) / max(n - 1, 1)
    tips = "".join(f"<rect x='{xs(i) - cw / 2:.1f}' y='0' width='{cw:.1f}' height='{h}' fill='transparent'><title>{pt(START + (i + 1) * step)}: {v:.2f} %/h = {v / budget:.1f}x budget (budget {budget:.2f} %/h)</title></rect>" for i, v in enumerate(vals)) if budget > 0 else ""
    return (f"<svg width='{w}' height='{h}'><rect x='0' y='0' width='{w}' height='{ys(budget):.1f}' fill='#ef4444' opacity='.07'/>"
            f"<line x1='0' x2='{w}' y1='{ys(budget):.1f}' y2='{ys(budget):.1f}' stroke='currentColor' opacity='.5' stroke-dasharray='4 3'><title>Budget {budget:.2f} %/h</title></line>"
            f"<polyline points='{pts}' fill='none' stroke='{col}' stroke-width='2'/>"
            f"<circle cx='{xs(n - 1):.1f}' cy='{ys(vals[-1]):.1f}' r='3' fill='{col}'/>{tips}</svg>")

def spark_budget(q, pk, w=300, h=44):
    """Quota left (%) since the first reading (the x-axis spans the readings, not the whole window). Dashed = the path we could take from the first reading and still land on the reserve at reset
    (slope = (left - reserve) / hours to reset). Line below dashed = ahead of budget (spending too fast)."""
    pts = [x for x in q["pts"] if x[0] >= START] or q["pts"][-2:]
    if len(pts) < 2: return "<span class='dim'>needs more readings</span>"
    t0, v0 = pts[0]
    b0 = (v0 - RES[pk]) / max((q["reset"] - t0) / 3600, 0.01)          # allowed burn, %/h
    path = lambda t: v0 - b0 * (t - t0) / 3600
    tN = pts[-1][0]
    ys_all = [v for _, v in pts] + [path(tN)]
    lo, hi = min(ys_all), max(ys_all)
    span = max(hi - lo, 0.3); lo -= span * .1; hi += span * .1; span = hi - lo
    xs = lambda t: 4 + (t - t0) / max(tN - t0, 1) * (w - 8)
    ys = lambda v: h - 4 - (v - lo) / span * (h - 8)
    line = " ".join(f"{xs(t):.1f},{ys(v):.1f}" for t, v in pts)
    col = "#ef4444" if pts[-1][1] < path(tN) - 0.05 else "#22c55e"
    tips = "".join(f"<circle cx='{xs(t):.1f}' cy='{ys(v):.1f}' r='4' fill='transparent'><title>{pt(t)}: {v:.1f}% left; budget path {path(t):.1f}% ({abs(v - path(t)):.1f} pts {'behind (overspending)' if v < path(t) else 'ahead (under budget)'})</title></circle>" for t, v in pts)
    return (f"<svg width='{w}' height='{h}'><line x1='{xs(t0):.1f}' y1='{ys(v0):.1f}' x2='{xs(tN):.1f}' y2='{ys(path(tN)):.1f}' stroke='currentColor' opacity='.55' stroke-dasharray='4 3'><title>Budget path: spend {b0:.2f} %/h from {v0:.1f}% and land on {RES[pk]}% at reset</title></line>"
            f"<polyline points='{line}' fill='none' stroke='{col}' stroke-width='2'/><circle cx='{xs(tN):.1f}' cy='{ys(pts[-1][1]):.1f}' r='3' fill='{col}'/>{tips}</svg>")

FULLM = {"Son5.5": "Claude Sonnet 5.5", "Opus5.5": "Claude Opus 5.5", "Haiku5.5": "Claude Haiku 5.5", "Neon": "Gemini 4 Neon", "Astra": "Codex gpt-6.3-astra", "M": "medium effort", "H": "high effort", "L": "low effort"}
def model_title(txt):
    parts = re.split(r"[/·]", txt)
    return "; ".join(f"{x} = {FULLM[x]}" for x in parts if x in FULLM)
def duration(h):
    return dur(h) if h >= 1 else f"{max(1, round(h*60))} min"

def dur(h):
    d = int(h // 24); hh = int(round(h - d * 24))
    if hh == 24: d, hh = d + 1, 0
    return f"{d}d {hh}h" if d else f"{hh}h"
def fmt(v, d=2): return "–" if v is None else f"{v:.{d}f}"

# per-provider "now" burn: measured for agy, token estimate for Claude Code/Codex
top_rows, notes = [], []
est_last = {}
for p in ("claude_code", "codex", "gemini", "claude_gpt_agy"):
    if p not in Q:
        top_rows.append(f"<tr><td><b>{NAMES[p]}</b></td><td colspan='6' class='dim'>Quota unavailable · risk unknown</td></tr>")
        continue
    q = Q[p]
    s15 = series(p, None, step=900, n=int(HOURS * 4))               # %/h in 15-min slices
    # smooth: trailing 45 min
    sm = [sum(s15[max(0, i - 2):i + 1]) / len(s15[max(0, i - 2):i + 1]) for i in range(len(s15))]
    est_now = series(p)[-1]
    est_last[p] = est_now
    mb = measured_burn(p) if p in ("gemini", "claude_gpt_agy") else None
    active = sum(m["now"] for (g, pk), m in meta.items() if pk == p)
    idle = active == 0 and (p in ("gemini", "claude_gpt_agy") or est_now == 0)
    now = 0.0 if idle else (mb if mb is not None else est_now)
    idx = now / q["budget"] if q["budget"] > 0 else None
    meter = measured_burn(p)
    source = "idle" if idle else "meter" if mb is not None else "estimate"
    sample = cur[p].get("as_of", cur["t"])
    if isinstance(sample, str): sample = iso(sample)
    # Claude Code and Codex only emit quota readings during active sessions;
    # when idle before reset, the last reading still holds.
    stale = q["reset"] <= NOW or (NOW - (sample or cur["t"]) > 1800 and not (idle and p in ("claude_code", "codex")))
    cls, verdict, detail = "ok", "On track", "Reserve intact"
    if stale:
        cls, verdict, detail = "idle", "Unknown", "Reading out of date"
    elif q["left"] <= 0:
        cls, verdict, detail = "bad", "Exhausted", "Wait for reset"
    elif q["budget"] <= 0:
        cls, verdict, detail = "bad", "At reserve", "Pause new work"
    elif idle:
        cls, verdict, detail = "idle", "Idle", "No active threads"
    elif now == 0 and meter is None:
        cls, verdict, detail = "idle", "Unknown", "Waiting for readings"
    elif now * q["H"] > q["left"]:
        empty = q["left"] / now
        gap = q["H"] - empty
        cls, verdict = "bad", "High risk"
        detail = f"Empty in {duration(empty)} · {duration(gap)} early"
    elif now > q["budget"]:
        cls, verdict, detail = "warn", "Reserve at risk", "Lasts to reset"
    elif meter is not None and meter > q["budget"]:
        cls, verdict, detail = "warn", "Watch", "Meter above budget"
    if not stale and idx and idx > 1 and q["left"] > 0:
        detail += f"<br>Cut burn by ~{100 * (1 - 1/idx):.0f}%"
    if meter is not None and not idle and mb is None and not stale:
        source += f" · meter {max(0.0, meter):.2f}"
    risk = f"<span class='badge {cls}'>{verdict}</span><div class='dim'>{detail}</div>"
    top_rows.append(f"<tr><td><b>{NAMES[p]}</b></td><td title='Share of the weekly quota still unused'>{q['left']:.0f}%</td>"
                    f"<td class='nw' title='Quota resets {pt(q['reset'], '%a %-d %b %-I:%M %p')}'>{dur(q['H'])}</td>"
                    f"<td class='{cls} num' title='Burn now divided by budget. 1.0x = exactly on budget'>{fmt(idx,1)}×</td>"
                    f"<td class='nw' title='Burn now / budget, in % of the weekly quota per hour. Budget = the burn that leaves {RES[p]}% at reset. Burn is {source}'>{fmt(now)} <span class='dim'>/ {fmt(max(0, q['budget']))}</span><div class='dim'>{source}</div></td>"
                    f"<td><span class='sp sp-burn'>{spark(sm, q['budget'])}</span><span class='sp sp-bud' style='display:none'>{spark_budget(q, p)}</span></td><td class='risk'>{risk}</td></tr>")

# ---------------------------------------------------------------- work table
rows = []
keys = {(g, pk) for (pk, g, ts, amt) in ev if ts >= START}
for g, pk in keys:
    if pk not in Q: continue
    s = series(pk, g)
    last, avg = s[-1], sum(s) / HOURS
    if last < 0.004 and avg < 0.004: continue
    m = meta.get((g, pk), None)
    models = "/".join(sorted(m["models"])) if m and m["models"] else "–"
    eff = "/".join(sorted(m["efforts"])) if m and m["efforts"] else ""
    thr = len(m["threads"]) if m else 0
    now_n = running_now.get((g, pk), 0)
    isdone = lambda t: TH.get(t, {}).get('settled') or (LAST.get(t, (NOW, ''))[1] == 'completed' and NOW - LAST[t][0] > 3600)
    done = bool(m and m['threads'] and all(isdone(t) for t in m['threads']))
    rows.append(dict(done=done, g=g, pk=pk, model=models + (f"·{eff}" if eff else ""), thr=thr, now=now_n, last=last, avg=avg,
                     x=(last / Q[pk]["budget"]) if Q[pk]["budget"] > 0 else None, s=s))
rows.sort(key=lambda r: -r["last"])
shown, rest = rows[:14], rows[14:]

def bars(arr, w=120, h=26):
    mx = max(arr) or 1; bw = w / len(arr)
    return "<svg width='%d' height='%d'>%s</svg>" % (w, h, "".join(
        "<rect x='%.1f' y='%.1f' width='%.1f' height='%.1f' fill='#3b82f6' rx='1'/>" % (i * bw + 1, h - 1 - (v / mx) * (h - 2), bw - 2, max((v / mx) * (h - 2), 0.5)) for i, v in enumerate(arr)))

PSHORT = {"claude_code": "Claude Code", "codex": "Codex", "gemini": "Gemini", "claude_gpt_agy": "Claude/GPT agy"}
body = ""
CHECK = "<span class='dot done' title='done: every thread here is settled'><svg width='11' height='11' viewBox='0 0 12 12'><path d='M2.2 6.4 4.9 9 9.9 3' fill='none' stroke='currentColor' stroke-width='1.9' stroke-linecap='round' stroke-linejoin='round'/></svg></span>"
def status_badge(n, done=False):
    if done and not n: return CHECK
    return (f"<span class='dot ok' title='{n} running'>{n}</span>" if n else
            "<span class='dot idle' title='paused'><svg width='10' height='10' viewBox='0 0 10 10'><rect x='1.5' y='1' width='2.4' height='8' rx='.6' fill='currentColor'/><rect x='6.1' y='1' width='2.4' height='8' rx='.6' fill='currentColor'/></svg></span>")
for r in shown:
    live = r["now"] > 0
    xv = r["x"] or 0
    lvl = "red" if xv >= 1.2 else "gray" if xv >= 0.43 else "blue" if xv < 0.1 else "green"
    cls = f"x-{lvl}" + ("" if live else " paused-x")
    body += (f"<tr class='{'' if live else 'paused'}'><td>{status_badge(r['now'], r['done'])}</td><td>{E(r['g'])}</td><td>{PSHORT[r['pk']]}</td><td title='{E(model_title(r['model']))}'>{E(r['model'])}</td>"
             f"<td class='num' title='Estimated {fmt(r['last'])}% of {PSHORT[r['pk']]}\\'s weekly quota used in the last hour'><b>{fmt(r['last'])}</b></td><td class='num' title='Average over the last {HOURS} hours'>{fmt(r['avg'])}</td>"
             f"<td class='num xcell {cls}' title='This work alone = {fmt(r['x'],2)}x the {PSHORT[r['pk']]} budget. Above 1.2x it would overspend it by itself'>{fmt(r['x'],2)}×</td><td>{bars(r['s'])}</td></tr>")
if rest:
    last = sum(r["last"] for r in rest); avg = sum(r["avg"] for r in rest)
    body += f"<tr class='dim'><td></td><td>{len(rest)} smaller groups</td><td></td><td></td><td class='num'>{fmt(last)}</td><td class='num'>{fmt(avg)}</td><td></td><td></td></tr>"

# unattributed (agy measured burn minus estimate)
gap = ""
for p in ("gemini", "claude_gpt_agy"):
    if p not in Q: continue
    mb = measured_burn(p)
    if p in Q and mb is not None and sum(m['now'] for (g, pk), m in meta.items() if pk == p) > 0:
        a = sum(r["last"] for r in rows if r["pk"] == p)
        if mb - a > 0.15:
            gap += f"<li>{NAMES[p]}: measured {mb:.2f} %/h but only {a:.2f} %/h traced to these threads. The rest is use I can't see here (calibration is rough for a provider with little history).</li>"


# ---------------------------------------------------------------- 3. big picture (1 / 3 / 7 days)
BIG = lambda g: g
PORDER = ["claude_code", "codex", "gemini", "claude_gpt_agy"]
PCOL = {"claude_code": "#f97316", "codex": "#14b8a6", "gemini": "#8b5cf6", "claude_gpt_agy": "#ec4899"}
big = {d: collections.defaultdict(lambda: collections.defaultdict(float)) for d in (1, 3, 7)}
det = {d: collections.defaultdict(lambda: collections.defaultdict(lambda: collections.defaultdict(float))) for d in (1, 3, 7)}
for pk, g, ts, amt, name in ev2:
    for d in (1, 3, 7):
        if ts >= NOW - d * 86400:
            big[d][BIG(g)][pk] += amt * coef.get(pk, 0)
            det[d][BIG(g)][name][pk] += amt * coef.get(pk, 0)
def stack(v, mx, label, d, w=170):
    tot = sum(v.values())
    if tot <= 0: return ""
    segs = "".join(f"<div class='seg' style='width:{max(v[p] / mx * w, 1):.1f}px;background:{PCOL[p]}' title='{E(label)} · {PSHORT[p]}: {v[p]:.1f} pts of its weekly quota ({100 * v[p] / tot:.0f}% of this row), last {d} day(s)'></div>" for p in PORDER if v.get(p, 0) > 0.02)
    return f"<div class='stack'>{segs}</div>"
def big_table(d):
    rows = sorted(big[d].items(), key=lambda kv: -sum(kv[1].values()))
    mx = max([sum(v.values()) for _, v in rows] + [1e-9])
    out = ""
    for gi, (g, v) in enumerate(rows):
        tot = sum(v.values())
        if tot < 0.05: continue
        cells = "".join(f"<td class='num' title='{v.get(p, 0):.1f}% of {PSHORT[p]} weekly quota went to {E(g)} in the last {d} day(s)'>{('%.1f' % v[p]) if v.get(p, 0) >= 0.05 else '<span class=dim>·</span>'}</td>" for p in PORDER)
        dets = sorted(det[d][g].items(), key=lambda kv: -sum(kv[1].values()))
        has = len(dets) > 1
        out += (f"<tr class='grp{' exp' if has else ''}' data-g='{d}-{gi}'><td><span class='caret'>{'▸' if has else ''}</span> {E(g)}</td>{cells}"
                f"<td class='num' title='Sum of the four columns: a ranking aid, not a unit'><b>{tot:.1f}</b></td><td>{stack(v, mx, g, d)}</td></tr>")
        if has:
            shown_d, rest_d = dets[:8], dets[8:]
            for name, dv in shown_d:
                dt_ = sum(dv.values())
                if dt_ < 0.05: continue
                dcells = "".join(f"<td class='num'>{('%.1f' % dv[p]) if dv.get(p, 0) >= 0.05 else '<span class=dim>·</span>'}</td>" for p in PORDER)
                out += f"<tr class='sub' data-p='{d}-{gi}'><td class='indent'>{E(name[:60])}</td>{dcells}<td class='num'>{dt_:.1f}</td><td>{stack(dv, mx, name, d)}</td></tr>"
            if rest_d:
                rv = collections.defaultdict(float)
                for _, dv in rest_d:
                    for p, x in dv.items(): rv[p] += x
                rcells = "".join(f"<td class='num'>{('%.1f' % rv[p]) if rv.get(p, 0) >= 0.05 else '<span class=dim>·</span>'}</td>" for p in PORDER)
                out += f"<tr class='sub dim' data-p='{d}-{gi}'><td class='indent'>{len(rest_d)} smaller</td>{rcells}<td class='num'>{sum(rv.values()):.1f}</td><td></td></tr>"
    ptot = {p: sum(v.get(p, 0) for v in big[d].values()) for p in PORDER}
    out += "<tr class='totals'><td>Provider total <span class='dim'>(pts of its weekly quota)</span></td>" + "".join(f"<td class='num'><b>{ptot[p]:.1f}</b></td>" for p in PORDER) + "<td></td><td></td></tr>"
    heads = "".join(f"<th class='num' title='{PSHORT[p]}'><span class='pdot' style='background:{PCOL[p]}'></span>{PSHORT[p]}</th>" for p in PORDER)
    return f"<table class='days'><tr><th>Work <span class='dim'>(click a row to expand)</span></th>{heads}<th class='num' title='Ranking aid: sum of the four providers'>Sum</th><th></th></tr>{out}</table>"
toggle = "".join(f"<input type='radio' name='win' id='w{d}' {'checked' if d == 1 else ''}><label for='w{d}'>{d} day{'s' if d > 1 else ''}</label>" for d in (1, 3, 7))
tables = "".join(f"<div class='win w{d}'>{big_table(d)}</div>" for d in (1, 3, 7))
section3 = f"""<h2>3. The big picture: what have we used?</h2>
<div class='toggle'>{toggle}{tables}</div>
<p class='sub'>Numbers are percentage points of each provider's <i>weekly</i> quota (100 = a whole week of it), so a column shows how much of that provider went where, and the Sum column ranks the work. Providers have different sizes, so Sum is a ranking aid, not a unit. Estimated with this week's average cost per token or running-hour, so older days are rougher.</p>"""

doc = f"""<!doctype html><html><head><meta charset='utf-8'><title>Pace report</title><style>
body{{font:14px/1.45 -apple-system,system-ui,sans-serif;margin:24px;max-width:1220px;color-scheme:light dark}}
h1{{margin:0 0 2px}} h2{{margin:28px 0 6px}} .dim,.sub{{opacity:.6;font-size:12px}}
table{{border-collapse:collapse;width:100%}} th,td{{text-align:left;padding:6px 8px;border-bottom:1px solid rgba(128,128,128,.25);vertical-align:middle}}
th{{font-size:12px;opacity:.7;font-weight:600}} td.num,th.num{{text-align:right;font-variant-numeric:tabular-nums}}
td.bad{{color:#ef4444;font-weight:600}} td.ok{{color:#16a34a;font-weight:600}} td.under{{color:#3b82f6;font-weight:600}}
td.num.bad,td.num.ok,td.num.under{{font-size:16px}}
.badge{{display:inline-block;padding:2px 9px;border-radius:999px;font-size:12px;font-weight:600;white-space:nowrap;border:1px solid}}
.badge.bad{{color:#ef4444;background:rgba(239,68,68,.12);border-color:rgba(239,68,68,.4)}} .badge.ok{{color:#16a34a;background:rgba(22,163,74,.12);border-color:rgba(22,163,74,.4)}} .dot{{display:inline-flex;align-items:center;justify-content:center;width:22px;height:22px;border-radius:50%;font-size:12px;font-weight:700}} .dot.ok{{background:#16a34a;color:#fff}} .dot.done{{background:rgba(22,163,74,.15);color:#16a34a}} .dot.idle{{background:rgba(128,128,128,.18);color:rgba(128,128,128,.9)}}
.badge.idle{{opacity:.6;color:inherit;border-color:rgba(128,128,128,.5);background:rgba(128,128,128,.1)}} tr.paused td{{opacity:.6}} tr.paused td:first-child{{opacity:1}} .toggle input{{position:absolute;opacity:0;pointer-events:none}} .toggle label{{display:inline-block;padding:4px 14px;margin:0 6px 8px 0;border:1px solid rgba(128,128,128,.45);border-radius:999px;cursor:pointer;font-size:13px}}
.toggle input:checked+label{{background:#3b82f6;border-color:#3b82f6;color:#fff;font-weight:600}} .win{{display:none}}
#w1:checked~.w1,#w3:checked~.w3,#w7:checked~.w7{{display:block}} tr.totals td{{border-top:2px solid rgba(128,128,128,.4);border-bottom:0}}
td.nw,th.nw{{white-space:nowrap}} tr.grp.exp{{cursor:pointer}} tr.grp.exp:hover td{{background:rgba(128,128,128,.08)}} .caret{{display:inline-block;width:12px;opacity:.6;transition:transform .12s}} tr.grp.open .caret{{transform:rotate(90deg)}}
tr.sub{{display:none}} tr.sub.show{{display:table-row}} tr.sub td{{font-size:13px;opacity:.85}} td.indent{{padding-left:30px}}
.stack{{display:flex;height:10px;border-radius:3px;overflow:hidden;gap:1px}} .seg{{height:10px}} .pdot{{display:inline-block;width:8px;height:8px;border-radius:50%;margin-right:5px}}
td.xcell{{font-variant-numeric:tabular-nums}} tr.paused td.xcell{{opacity:1}}
td.x-red{{color:#ef4444;font-weight:700;font-size:15px}} td.x-gray{{color:inherit;opacity:.7}} td.x-green{{color:#16a34a;font-weight:600}} td.x-blue{{color:#3b82f6;font-weight:600}}
td.paused-x.x-red{{color:#d99a9a;font-weight:600}} td.paused-x.x-green{{color:#9bc4a8}} td.paused-x.x-blue{{color:#9db8e6}} tr.paused td.x-gray{{opacity:.5}}
.badge.under{{color:#3b82f6;background:rgba(59,130,246,.12);border-color:rgba(59,130,246,.4)}}
</style></head><body>
<h1>Pace report</h1>
<div class='sub'>{pt(NOW, '%a %-d %b, %-I:%M %p')} · last {HOURS} h · estimates</div>

<h2>1. Are we on budget?</h2>
<table><tr><th>Provider</th><th title='Quota still unused this week'>Left</th><th title='Time until the weekly quota resets'>Resets in</th><th class='num' title='Burn now ÷ budget. 1.0× = on budget, 2× = twice too fast'>× budget</th><th class='nw' title='Percent of the weekly quota used per hour now, then the budget that would exactly last until reset'>Burn / budget %/h</th><th title='Click to switch. Burn: %/h, above the dashed line = faster than budget. Budget: quota left, below the dashed path = overspending. Hover the line for each reading'><button id='spt' type='button' style='font:inherit;cursor:pointer'>Burn</button>, last {HOURS} h <span class='dim' id='spn'>(dashed = budget)</span></th><th>Early depletion risk</th></tr>
{''.join(top_rows)}</table>
<p class='sub'><b>If this pace continues</b>, high risk means the weekly quota runs out before reset. The suggested cut brings hourly use back to budget with the reserve intact. It is a target, not a throttle already applied.</p>
<p class='sub'>Burn and budget are weekly quota points per hour. The meter tracks recent quota readings and may lag the last hour’s token estimate. The dashed line marks the budget.</p>

<h2>2. What is using it? Share of each provider's weekly quota, per hour</h2>
<table><tr><th></th><th>Work</th><th>Provider</th><th title='Son = Sonnet, Neon = Gemini 4 Neon, Astra = Codex gpt-6.3-astra. Effort: L/M/H'>Model·effort</th><th class='num' title='Percent of that provider weekly quota used in the last hour (estimate)'>Last hr %/h</th><th class='num' title='Same, averaged over the window'>{HOURS}-h avg %/h</th><th class='num' title='This row alone ÷ that provider budget from table 1'>× that provider's budget</th><th>Per hour</th></tr>
{body}</table>
<p class='sub'>Sorted by the last hour. A green number = threads running now; a grey pause icon = <b>paused</b> (idle but not finished); a green check = <b>done</b> (every thread in the row is settled, or finished its last turn over an hour ago). <b>× budget colours:</b> red ≥ 1.2×, grey around 1 (0.43–1.2), green below 0.43×, blue below 0.1× (basically idle). Paused rows use washed-out versions of the same colours: it's history, not a warning. <b>%/h</b> = percentage points of that provider's weekly quota. <b>× budget</b> = this row alone ÷ the provider's budget in table 1 (1.0× means this work alone would spend everything we have left). Models: Son = Sonnet, Neon = Gemini 4 Neon, Astra = Codex gpt-6.3-astra. Effort: L/M/H.</p>
{('<ul class="sub">' + gap + '</ul>') if gap else ''}
<p class='sub'><b>How these are estimated.</b> Claude Code and Codex: fresh tokens (input + output + cache writes, no cache reads) × the week's average cost per token. Antigravity shows no token counts, so Gemini and Claude/GPT-agy use running time × the week's average cost per running-hour, which counts waiting the same as working. Heavy models cost more per token than light ones, which this averages out, so treat each row as ±50% and use it to rank, not to bill.</p>
{section3}
<script>document.querySelectorAll('tr.grp.exp').forEach(function(r){{r.addEventListener('click',function(){{var o=r.classList.toggle('open');document.querySelectorAll('tr.sub[data-p="'+r.dataset.g+'"]').forEach(function(x){{x.classList.toggle('show',o)}})}})}})</script>
<script>(function(){{var b=document.getElementById('spt'),n=document.getElementById('spn'),m=0;if(!b)return;b.addEventListener('click',function(){{m=1-m;b.textContent=m?'Budget':'Burn';n.textContent=m?'(line = quota left; dashed = budget path)':'(dashed = budget)';document.querySelectorAll('.sp-burn').forEach(function(x){{x.style.display=m?'none':''}});document.querySelectorAll('.sp-bud').forEach(function(x){{x.style.display=m?'':'none'}})}})}})()</script>
</body></html>"""
# Publish a complete report even when readers refresh mid-write.
tmp = f"{GOV}/report.{os.getpid()}.tmp"
with open(tmp, "w") as out:
    out.write(doc)
os.replace(tmp, f"{GOV}/report.html")
print(f"{GOV}/report.html", len(doc), {p: round(coef[p], 8) for p in coef})
