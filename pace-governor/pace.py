#!/usr/bin/env python3
"""Read provider quotas, append to history.jsonl, print pace table with measured burn.
Usage: python3 pace.py [--no-log]"""
import json, subprocess, sys, glob, os, time, datetime as dt
from storage import ROOT, GOV as HOME, LIVE
import maintenance
if "--no-log" not in sys.argv:
    maintenance.command(ROOT)
HIST = os.path.join(HOME, "history.jsonl")
RESERVE = {"gemini": 3.0, "claude_gpt_agy": 2.0, "codex": 2.0, "claude_code": 2.0}
WEEK_H = 168.0
now = time.time()

def agy():
    out = subprocess.run(["agy", "usage", "--json"], capture_output=True, text=True, timeout=60).stdout
    d = json.loads(out)["command"]["data"]["groups"]
    res = {}
    for g in d:
        key = "gemini" if g["name"].startswith("Gemini") else "claude_gpt_agy"
        b = {x["window"]: x for x in g["buckets"]}
        w, f = b.get("weekly", {}), b.get("5h", {})
        reset = w.get("reset_time")
        res[key] = {
            "remaining": round(100 * w.get("remaining_fraction", 1), 2),
            "reset": dt.datetime.fromisoformat(reset.replace("Z", "+00:00")).timestamp() if reset else None,
            "five_h": round(100 * f.get("remaining_fraction", 1), 1),
        }
    return res

def codex():
    files = sorted(glob.glob(os.path.expanduser("~/.codex/sessions/*/*/*/*.jsonl")), key=os.path.getmtime)
    for f in reversed(files[-20:]):
        last = None
        with open(f, errors="ignore") as fh:
            for line in fh:
                if '"rate_limits"' in line:
                    last = line
        if last:
            o = json.loads(last)
            def find(x):
                if isinstance(x, dict):
                    if "rate_limits" in x and isinstance(x["rate_limits"], dict):
                        return x["rate_limits"]
                    for v in x.values():
                        r = find(v)
                        if r: return r
                elif isinstance(x, list):
                    for v in x:
                        r = find(v)
                        if r: return r
            rl = find(o)
            if rl and rl.get("primary"):
                p = rl["primary"]; s = rl.get("secondary") or {}
                return {"remaining": round(100 - p["used_percent"], 2), "reset": p["resets_at"],
                        "five_h": round(100 - s["used_percent"], 1) if s.get("used_percent") is not None else None,
                        "as_of": os.path.getmtime(f)}
    return None

def claude_code():
    """Newest genuine rate_limit_event Claude Code wrote to T3's provider logs (utilization is rounded to 0.01)."""
    best = None
    logs = sorted(glob.glob(os.path.expanduser("~/.t3/userdata/logs/provider/events.*.log")), key=os.path.getmtime, reverse=True)[:40]
    for f in logs:
        try:
            with open(f, errors="ignore") as fh:
                for line in fh:
                    if '"type":"rate_limit_event"' not in line or '"direction":"incoming"' not in line or "tool_result" in line: continue
                    i = line.find('{"provider"')
                    try: p = json.loads(line[i:])["event"]["payload"]
                    except Exception: continue
                    if p.get("type") != "rate_limit_event": continue
                    ts = line[1:25]
                    if not best or ts > best[0]: best = (ts, p.get("rate_limit_info", {}))
        except OSError: pass
    if not best: return None
    w = (best[1].get("unifiedWindows") or {}).get("seven_day") or {}
    if "utilization" not in w: return None
    return {"remaining": round(100 - 100 * w["utilization"], 2), "reset": w["resetsAt"], "five_h": None, "as_of": best[0]}

snap = {"t": now}
if LIVE:
    try: snap.update(agy())
    except Exception as e: snap["agy_error"] = str(e)
c = codex() if LIVE else None
if c: snap["codex"] = c
cc = claude_code() if LIVE else None
if cc: snap["claude_code"] = cc

hist = []
if os.path.exists(HIST):
    with open(HIST) as fh:
        hist = [json.loads(l) for l in fh if l.strip()]
if "--no-log" not in sys.argv:
    with open(HIST, "a") as fh: fh.write(json.dumps(snap) + "\n")

def pt(ts): return dt.datetime.fromtimestamp(ts).strftime("%a %-d %b %-I:%M %p PT")
print(f"Pace at {pt(now)}")
print(f"{'provider':16} {'left%':>6} {'week%left':>9} {'ahead':>6} {'5h%':>5} {'target/h':>8} {'burn/h 1h':>9} {'burn/h 3h':>9} {'proj@reset':>10}  reset")
for k in ["gemini", "claude_gpt_agy", "codex", "claude_code"]:
    s = snap.get(k)
    if not s or not s.get("reset"): print(f"{k:16} n/a"); continue
    H = max((s["reset"] - now) / 3600, 0.01)
    wl = 100 * H / WEEK_H
    target = (s["remaining"] - RESERVE[k]) / H
    def burn(hours):
        old = [h for h in hist if k in h and h[k].get("reset") == s["reset"] and now - h["t"] >= hours * 3600 * 0.8]
        if not old: return None
        o = old[-1]
        dh = (now - o["t"]) / 3600
        return (o[k]["remaining"] - s["remaining"]) / dh
    b1, b3 = burn(1), burn(3)
    b = b1 if b1 is not None else b3
    proj = s["remaining"] - b * H if b is not None else None
    f = lambda x, n=2: "–" if x is None else f"{x:.{n}f}"
    print(f"{k:16} {s['remaining']:6.1f} {wl:9.1f} {s['remaining']-wl:+6.1f} {f(s.get('five_h'),0):>5} {target:8.3f} {f(b1,3):>9} {f(b3,3):>9} {f(proj,1):>10}  {pt(s['reset'])}")
print("ahead = left% − week%left (negative = burning faster than even pace). target/h = (left − reserve)/hours.")
print("claude_code = Claude Code rate_limit_event from T3 provider logs (as of last event; 1-point resolution).")
