#!/usr/bin/env python3
"""Record a portfolio-manager action: python3 log.py --kind <priority|resources|provider|model|thread|snooze|policy|other> --ws <id|all> --summary "..." [--reason "..."] [--dir up|down|hold] [--by governor|owner]
Writes the SQLite changelog and appends a line to decisions.md. Times are Pacific."""
import argparse, sqlite3, os, time, datetime as dt
from storage import ROOT, GOV, DB
import maintenance, fcntl, sys
from pathlib import Path
maintenance.command(ROOT)
ap = argparse.ArgumentParser()
for k in ("kind", "ws", "summary"): ap.add_argument("--" + k, required=True)
ap.add_argument("--reason", default=""); ap.add_argument("--dir", default=""); ap.add_argument("--by", default="governor")
ap.add_argument("--convex", metavar="OPERATION_ID", help="Commit remotely first, reuse this ID on retry")
a = ap.parse_args()
# Serialize both local CLI paths through the Markdown projection.
lock = (ROOT / ".action-log.lock").open("a")
fcntl.flock(lock, fcntl.LOCK_EX)
operation = vars(a).pop("convex")
if operation is not None:
    os.umask(0o077)
    sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "cloud"))
    import sync
    if sync.ROOT.resolve() != ROOT or sync.GOV.resolve() != ROOT:
        sys.exit("Convex logging requires matching standalone roots")
    try:
        sync.sync(action=(operation, vars(a)))
    except Exception as error:
        sys.exit(f"Action unconfirmed ({type(error).__name__}). Retry with the same ID and fields.")
    print("logged")
    sys.exit(0)
db = sqlite3.connect(DB)
db.execute("create table if not exists actions(ts integer, kind text, ws text, summary text, reason text, dir text, by text)")
now = int(time.time()); db.execute("insert into actions values (?,?,?,?,?,?,?)", (now, a.kind, a.ws, a.summary, a.reason, a.dir, a.by)); db.commit()
t = dt.datetime.now().astimezone().strftime("%-I:%M %p") + " PT"
open(f"{GOV}/decisions.md", "a").write(f"- {t} · [{a.kind}/{a.ws}] {a.summary}" + (f" Why: {a.reason}" if a.reason else "") + "\n")
print("logged")
