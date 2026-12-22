"""Reconcile the exact decrypted export with manager sources and desktop HTML."""
import json
import os
from pathlib import Path
import subprocess
import sys
import tempfile
import time
from datetime import datetime

AUDIT = Path(__file__).resolve().parent
if not (AUDIT / "audit.py").exists():
    AUDIT = AUDIT.parent / "pace-governor"
sys.path.insert(0, str(AUDIT))
import audit


def membership(state, optional):
    view = state["view"]
    expected = {}
    for w in view["workstreams"]:
        ws = w["ws"]
        raw = state["files"].get("milestones/" + ws + ".json")
        if raw is None and ws in optional and w["total"] is None and w["done"] is None:
            continue
        if not raw:
            raise ValueError("Missing manager report")
        report = json.loads(raw)
        items = report["milestones"]
        datetime.strptime(report["updated"], "%Y-%m-%d %I:%M %p PT")
        if report["workstream"] != ws or not isinstance(items, list):
            raise ValueError("Invalid manager report")
        if len(items) != w["total"] or sum(m["status"] == "done" for m in items) != w["done"]:
            raise ValueError("Progress drift")
        for m in items:
            mid = m["id"]
            if (not isinstance(mid, str) or not mid.strip() or (ws,mid) in expected or
                not isinstance(m["name"], str) or not m["name"].strip() or
                m["status"] not in ("done","todo","blocked","in-progress")):
                raise ValueError("Invalid milestone")
            expected[ws,mid] = dict(ws=ws, id=mid, name=m["name"], status=m["status"],
                est_hours=m.get("estHoursLeft"), basis=m.get("basis"), updated=report["updated"])
    for rows in (view["milestones"], state["rows"]["milestones"]):
        if len(rows) != len(expected) or {(m["ws"], m["id"]):m for m in rows} != expected:
            raise ValueError("Current milestone mismatch")
    return len(expected)


def check(state, root, gov, overview, home):
    optional = set(os.getenv("PORTFOLIO_UNREPORTED","").split(","))
    count = membership(state, optional)
    issues = []
    def issue(reason, key):
        issues.append(reason)
    config = (json.loads(state["files"]["portfolio.json"]) if gov != root
              else json.loads(state["rows"]["settings"][0]["document"]))
    pending = audit.batches(gov, time.time(), issue)
    audit.compare(audit.snapshot(root/"portfolio.db"), state, config["workstreams"], issue, pending)
    audit.overview(overview, state["view"], issue)
    if issues:
        raise RuntimeError(str(sorted(set(issues))))
    with tempfile.NamedTemporaryFile(mode="w", dir=home) as f:
        json.dump(dict(rows=state["rows"], view=state["view"]), f)
        f.flush()
        args = [sys.executable, str(AUDIT/"audit.py"), "--root", str(root), "--export", f.name]
        if root != gov:
            args.extend(["--gov", str(gov)])
        result = subprocess.run(args, capture_output=True, text=True, timeout=20)
        (home/"audit.log").write_text(result.stdout + result.stderr)
        # Coverage and routing findings remain visible in the private log. Current
        # rows, desktop rendering and the export must independently agree above.
        if result.returncode not in (0,1) or result.stderr or not result.stdout.startswith("Snapshot "):
            raise RuntimeError("Audit unavailable")
        for line in result.stdout.splitlines()[1:]:
            if line.startswith(("target ", "export ", "different generations", "missing stored", "extra stored",
                                "milestone drift", "progress drift", "invalid milestone", "duplicate ",
                                "missing snapshot", "priority drift", "policy drift", "run state drift")):
                raise RuntimeError("Export mismatch. See private audit log.")
    print("Verified", count, "current milestones and", len(pending), "pending batches")
