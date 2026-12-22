#!/usr/bin/env python3
"""Record a portfolio-manager action: python3 log.py --kind <priority|resources|provider|model|thread|snooze|policy|other> --ws <id|all> --summary "..." [--reason "..."] [--dir up|down|hold] [--by governor|owner]
Writes the SQLite changelog and appends a line to decisions.md. Times are Pacific."""
import argparse, sqlite3, os, time, datetime as dt
from storage import ROOT, GOV, DB
import maintenance, secrets, sys, re
import action_writer
maintenance.command(ROOT)
ap = argparse.ArgumentParser()
for k in ("kind", "ws", "summary"): ap.add_argument("--" + k)
ap.add_argument("--reason", default=""); ap.add_argument("--dir", default=""); ap.add_argument("--by", default="governor")
mode = ap.add_mutually_exclusive_group()
mode.add_argument("--enable-convex-actions", action="store_true")
mode.add_argument("--replay", action="store_true")
mode.add_argument("--convex", metavar="OPERATION_ID", help="Commit remotely first, reuse this ID on retry")
a = ap.parse_args()
with action_writer.writer() as enabled:
    fields = vars(a)
    enable = fields.pop("enable_convex_actions")
    replay = fields.pop("replay")
    operation = fields.pop("convex")
    if enable or replay:
        if len(sys.argv) != 2:
            ap.error("Run activation or replay separately")
        result = action_writer.publish(("enable" if enable else "replay", None))
        if replay:
            print("Recovered " + result if result else "No pending action")
        sys.exit(0)
    if any(fields[k] is None for k in ("kind", "ws", "summary")):
        ap.error("Expected --kind, --ws and --summary")
    if enabled or operation is not None:
        if operation is None:
            operation = secrets.token_hex(32)
        if not re.fullmatch("[0-9a-f]{64}", operation):
            ap.error("Expected 64 lowercase hex digits")
        try:
            action_writer.publish((operation, fields))
        except Exception as error:
            sys.exit(f"Action unconfirmed ({type(error).__name__}). ID {operation}. Check the pending ID before retry.")
        print("logged", operation)
        sys.exit(0)
    db = sqlite3.connect(DB)
    db.execute("create table if not exists actions(ts integer, kind text, ws text, summary text, reason text, dir text, by text)")
    now = int(time.time()); db.execute("insert into actions values (?,?,?,?,?,?,?)", (now, a.kind, a.ws, a.summary, a.reason, a.dir, a.by)); db.commit()
    t = dt.datetime.now().astimezone().strftime("%-I:%M %p") + " PT"
    open(f"{GOV}/decisions.md", "a").write(f"- {t} · [{a.kind}/{a.ws}] {a.summary}" + (f" Why: {a.reason}" if a.reason else "") + "\n")
    print("logged")
