#!/usr/bin/env python3
"""Record a portfolio-manager action: python3 log.py --kind <priority|resources|provider|model|thread|snooze|policy|other> --ws <id|all> --summary "..." [--reason "..."] [--dir up|down|hold] [--by governor|owner]
Writes the SQLite changelog and appends a line to decisions.md. Times are Pacific."""
import argparse, sqlite3, os, time, datetime as dt
from storage import ROOT, GOV, DB
import maintenance
maintenance.command(ROOT)
ap = argparse.ArgumentParser()
for k in ("kind", "ws", "summary"): ap.add_argument("--" + k, required=True)
ap.add_argument("--reason", default=""); ap.add_argument("--dir", default=""); ap.add_argument("--by", default="governor")
a = ap.parse_args()
db = sqlite3.connect(DB)
db.execute("create table if not exists actions(ts integer, kind text, ws text, summary text, reason text, dir text, by text)")
now = int(time.time()); db.execute("insert into actions values (?,?,?,?,?,?,?)", (now, a.kind, a.ws, a.summary, a.reason, a.dir, a.by)); db.commit()
t = dt.datetime.now().astimezone().strftime("%-I:%M %p") + " PT"
open(f"{GOV}/decisions.md", "a").write(f"- {t} · [{a.kind}/{a.ws}] {a.summary}" + (f" Why: {a.reason}" if a.reason else "") + "\n")
print("logged")
