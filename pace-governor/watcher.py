#!/usr/bin/env python3
"""Pace-governor watcher: free (no model tokens). Polls the T3 state DB every 60 s,
every 10 min reads quotas; wakes the governor thread through its webhook on triggers.
Triggers: >=3 new threads in 10 min; any new thread on a provider flagged HOLD; a provider whose
1-h burn exceeds 2x its target; running-thread count >= 8."""
import json, os, sqlite3, subprocess, time, urllib.request, collections
from storage import GOV as H, CODE, LIVE, ROOT
import maintenance
import sys
if not LIVE: raise SystemExit("Set PORTFOLIO_LIVE=1 to enable the watcher")
DB = "file:" + os.path.expanduser("~/.t3/userdata/statev2.sqlite") + "?mode=ro"
URL = open(f"{H}/webhook.url").read().strip()
COOLDOWN, NEW_N, NEW_WIN, MAX_RUN = 600, 3, 600, 8
last_running = 0
global_dummy = 0
seen, new_times, last_fire, last_quota = None, collections.deque(), 0, 0

def threads():
    c = sqlite3.connect(DB, uri=True, timeout=5)
    rows = c.execute("""select thread_id,title,created_at,
        json_extract(payload_json,'$.modelSelection.instanceId'),
        json_extract(payload_json,'$.modelSelection.model'),
        json_extract(payload_json,'$.modelSelection.options')
        from orchestration_v2_projection_threads where deleted_at is null and archived_at is null""").fetchall()
    run = {r[0] for r in c.execute("select distinct thread_id from orchestration_v2_projection_runs where status in ('running','starting','preparing','queued')")}
    c.close()
    return rows, run

def fire(reason, detail):
    global last_fire
    if time.time() - last_fire < COOLDOWN: return
    last_fire = time.time()
    json.dump({"t": time.strftime("%Y-%m-%d %H:%M:%S"), "reason": reason, "detail": detail}, open(f"{H}/trigger.json", "w"), indent=1)
    body = json.dumps({"key": reason, "reason": reason}).encode()
    try: urllib.request.urlopen(urllib.request.Request(URL, body, {"Content-Type": "application/json", "User-Agent": "pace-watcher/1"}), timeout=15)
    except Exception as e: open(f"{H}/watcher.log", "a").write(f"{time.ctime()} webhook error {e}\n")

@maintenance.producer(ROOT)
def tick():
    global seen, last_running, last_quota
    try:
        rows, running = threads()
        ids = {r[0] for r in rows}
        if seen is None: seen = ids
        fresh = [r for r in rows if r[0] not in seen]
        seen |= ids
        for r in fresh: new_times.append(time.time())
        while new_times and time.time() - new_times[0] > NEW_WIN: new_times.popleft()
        hold = json.load(open(f"{H}/budget.json")).get("hold", []) if os.path.exists(f"{H}/budget.json") else []
        if len(new_times) >= NEW_N:
            fire("new-threads", [{"id": r[0], "title": r[1], "provider": r[3], "model": r[4], "opts": r[5]} for r in fresh])
        elif any(r[3] in hold or (r[3] == "antigravity" and "gemini" in hold and "gemini" in (r[4] or "")) for r in fresh):
            fire("new-thread-on-hold", [{"id": r[0], "title": r[1], "provider": r[3], "model": r[4]} for r in fresh])
        elif len(running) >= MAX_RUN and len(running) > last_running:
            fire("many-running", len(running))
        last_running = len(running)
        if time.time() - last_quota > 600:
            last_quota = time.time()
            out = subprocess.run([sys.executable, str(CODE / "pace.py")], **maintenance.child_options(), capture_output=True, text=True, timeout=90).stdout
            bad = []
            for line in out.splitlines():
                p = line.split()
                if p and p[0] in ("gemini", "claude_gpt_agy", "codex", "claude_code") and len(p) >= 8 and p[6] != "–":
                    try:
                        if float(p[6]) > 2 * float(p[5]) and float(p[6]) > 0.05: bad.append(line)
                    except ValueError: pass
            if bad: fire("burn-spike", bad)
    except Exception as e:
        open(f"{H}/watcher.log", "a").write(f"{time.ctime()} {e}\n")


while True:
    try:
        tick()
    except maintenance.Paused:
        pass
    time.sleep(60)
