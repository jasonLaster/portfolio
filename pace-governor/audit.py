"""Read-only Portfolio reconciliation. Findings contain private identifiers.

Run test_audit.py for synthetic checks. For standalone installations use
audit.py --root DATA --desktop. For split storage add --gov REPORTS.
Use --export FILE with a private local snapshot or decrypted bridge capture
(rows and view) from the same generation. No cloud credentials are needed.
Exit 1 means review findings, including coverage gaps and timing differences.
Recheck after the next normal refresh before treating drift as persistent.
"""
import argparse
import glob
from collections import Counter
from contextlib import closing
from datetime import datetime
from html import unescape
import json
from pathlib import Path
import re
import sqlite3
import sys
import time
from urllib.request import urlopen
from zoneinfo import ZoneInfo

PT = ZoneInfo("America/Los_Angeles")
POLICY = dict(closed="Closed", paused="Paused", pending="Queued", snoozedUntil="Snoozed")


def report_time(value):
    """Normalize manager timestamps for display while preserving source values."""
    if not isinstance(value, str):
        raise ValueError("Missing report timestamp")
    if value.endswith(" PT"):
        return datetime.strptime(value, "%Y-%m-%d %I:%M %p PT").replace(tzinfo=PT)
    stamp = datetime.fromisoformat(value[:-1] + "+00:00" if value.endswith("Z") else value)
    if stamp.tzinfo is None:
        raise ValueError("Report timestamp requires an offset")
    return stamp.astimezone(PT)


def read_db(path):
    db = sqlite3.connect(path.resolve().as_uri() + "?mode=ro", uri=True, timeout=2)
    db.row_factory = sqlite3.Row
    db.execute("pragma query_only=on")
    db.execute("begin")
    return closing(db)


def snapshot(path):
    with read_db(path) as db:
        ts = db.execute("select max(ts) from snapshots").fetchone()[0]
        return dict(ts=ts, workstreams=[dict(r) for r in db.execute(
            "select * from snapshots where ts=?", (ts,))],
            milestones=[dict(r) for r in db.execute("select * from milestones")])


def activity(path, streams, issue):
    running, opened = Counter(), Counter()
    managers = {}
    for w in streams:
        for _, tid in w.get("managers", []):
            if tid in managers:
                issue("duplicate manager", w["id"])
            managers[tid] = w["id"]
    with read_db(path) as db:
        active = Counter(r[0] for r in db.execute("""
            select thread_id from orchestration_v2_projection_runs
            where status in ('running','starting','waiting')"""))
        for tid, title, raw in db.execute("""
            select thread_id,title,payload_json from orchestration_v2_projection_threads
            where archived_at is null and deleted_at is null"""):
            payload = json.loads(raw)
            group = (payload.get("group") or {}).get("name")
            matches = [w["id"] for w in streams if group and group in w.get("groups", [])]
            if not matches:
                matches = [w["id"] for w in streams if any(
                    re.search(p, title or "") for p in w.get("titles", []))]
            owner = managers.pop(tid, None)
            key = matches[0] if matches else None
            if owner and owner != key:
                issue("manager routed elsewhere", owner)
            if len(matches) > 1 and (active[tid] or owner):
                issue("ambiguous routing", key)
            if active[tid] > 1:
                issue("multiple active runs per thread", key)
            if key:
                running[key] += active.pop(tid, 0)
                opened[key] += not payload.get("settledAt")
        if active:
            issue("unassigned active runs", sum(active.values()))
        for owner in managers.values():
            issue("manager missing or archived", owner)
    return running, opened


def index(rows, fields, issue):
    result = {}
    for row in rows:
        key = tuple(row[k] for k in fields)
        if key in result:
            issue("duplicate key", key)
        result[key] = row
    return result


def reconcile(data, streams, reports, prd, counts, now, issue):
    if not data["ts"] or data["ts"] > now + 60:
        issue("missing or future snapshot", "-")
    rows = index(data["workstreams"], ["ws"], issue)
    stored = index(data["milestones"], ["ws", "id"], issue)
    keys = {w["id"] for w in streams}
    if len(keys) != len(streams):
        issue("duplicate stream", "-")
    for key in (set(reports) | {k for k in prd if not k.startswith("_")} |
                {k for k, in rows}) - keys:
        issue("unregistered source", key)
    for w in streams:
        k = w["id"]
        row = rows.get((k,), {})
        if not row:
            issue("missing snapshot", k)
        flags = [label for flag, label in POLICY.items() if w.get(flag)]
        if len(flags) > 1:
            issue("multiple policies", k)
        expected = "done" if w.get("closed") else "snooze" if flags else None
        if expected and row.get("state") != expected or not flags and row.get("state") == "snooze":
            issue("policy drift", k)
        if not flags and bool(row.get("running")) != (row.get("state") == "run"):
            issue("run state drift", k)
        if row.get("priority") != w["priority"]:
            issue("priority drift", k)
        for field, counter in zip(("running", "open_threads"), counts):
            if row.get(field) != counter[k]:
                issue("recheck " + field + " (snapshot, live)", (k, row.get(field), counter[k]))
        report = reports.get(k)
        items = report["milestones"] if report else []
        ids = set()
        if report is None:
            issue("no report", k)
        else:
            if report.get("workstream") != k:
                issue("report identity", k)
            try:
                stamp = report_time(report["updated"])
                age = now - stamp.timestamp()
                active = counts[0][k] or any(m["status"] == "in-progress" for m in items)
                if age < -60:
                    issue("future report", k)
                if not any(w.get(f) for f in ("paused","closed","snoozedUntil")) and (
                        not items or any(m["status"] != "done" for m in items)) and age > (6 if active else 24)*3600:
                    issue("stale report", k)
            except (KeyError, TypeError, ValueError):
                issue("invalid report time", k)
        total = len(items) if report is not None else None
        done = sum(m["status"] == "done" for m in items) if report is not None else None
        if w.get("brief", "").startswith("Finished") and total and done != total:
            issue("finished brief with open milestones", k)
        if (row.get("done"), row.get("total")) != (done, total):
            issue("progress drift", k)
        for m in items:
            mid = m.get("id")
            if not mid or mid in ids:
                issue("invalid milestone id", (k, mid))
            ids.add(mid)
            old = stored.pop((k, mid), None)
            if old is None:
                issue("missing stored milestone", (k, mid))
            elif any(old.get(f) != v for f, v in dict(name=m.get("name"), status=m["status"],
                    basis=m.get("basis"), est_hours=m.get("estHoursLeft"), updated=report.get("updated")).items()):
                issue("milestone drift", (k, mid))
        goals = prd.get(k, {}).get("goals", [])
        if not goals:
            issue("summary goal only" if w.get("goal") else "missing goal", k)
        linked = set()
        for g in goals:
            links = g.get("ms", [])
            if not g.get("text"):
                issue("empty goal", (k, g.get("id")))
            if not links and items:
                issue("unlinked goal", (k, g.get("id")))
            for mid in set(links) - ids:
                issue("broken goal link", (k, g.get("id"), mid))
            linked.update(links)
        if ids - linked:
            issue("milestones without goal", (k, len(ids - linked)))
    for key in stored:
        issue("extra stored milestone", key)


def batches(gov, now, issue):
    path = gov/"batch-markers.json"
    pending = set()
    if not path.exists():
        return pending
    for k, pattern in json.loads(path.read_text()).items():
        for folder in glob.glob(str(Path(pattern).expanduser())):
            for stage in ("read", "audit"):
                marker = Path(folder)/(stage + "-batch.json")
                if not marker.exists():
                    continue
                stamp = marker.stat().st_mtime
                result = marker.with_name("audit.json")
                if stage == "audit" and result.exists() and result.stat().st_mtime >= stamp:
                    continue
                job = json.loads(marker.read_text())
                if not (job.get("id") if stage == "read" else job.get("complete") and job.get("ids")):
                    issue("incomplete batch marker", k)
                elif not 0 <= now - stamp < 86400:
                    issue("batch outside tracking window", k)
                else:
                    pending.add(k)
    return pending


def compare(source, target, streams, issue, pending=()):
    if "view" in target:
        raw = target["rows"]
        ts = max(r["ts"] for r in raw["snapshots"])
        if ts != source["ts"]:
            issue("different generations, retry", ts)
            return
        for table in ("snapshots", "milestones"):
            rows = [r for r in raw[table] if table != "snapshots" or r["ts"] == ts]
            local = source["workstreams" if table == "snapshots" else table]
            if sorted(json.dumps(r, sort_keys=True) for r in rows) != sorted(
                    json.dumps(r, sort_keys=True) for r in local):
                issue("export storage drift", table)
        target = target["view"]
    if source["ts"] != target["ts"]:
        issue("different generations, retry", target["ts"])
        return
    settings = {w["id"]: w for w in streams}
    for table, fields in (("workstreams", ["ws"]), ("milestones", ["ws", "id"])):
        left = index(source[table], fields, issue)
        right = index(target[table], fields, issue)
        for key in left.keys() ^ right.keys():
            issue("target membership", key)
        for key in left.keys() & right.keys():
            expected = dict(left[key])
            if table == "workstreams" and key[0] in settings:
                w = settings[key[0]]
                policy = next((label for f,label in POLICY.items() if w.get(f)), None)
                expected.update(label=w["name"], policy=policy,
                                batch_pending=key[0] in pending,
                                group="Running" if expected["running"] or key[0] in pending else policy or "Idle")
            for field, value in expected.items():
                if field not in right[key] or right[key][field] != value:
                    issue("target " + field, key)


def overview(html, data, issue):
    found = set()
    if 'class="rows ws"' in html or "class='rows ws'" in html:
        for ul in re.findall(r"""<ul\b[^>]*class=['"]rows ws['"][^>]*>(.*?)</ul>""", html, re.S):
            for li in re.findall(r"<li\b.*?</li>", ul, re.S):
                link = re.search(r"""href=['"]/?ws-([\w-]+)\.html['"]>(.*?)</a>""", li, re.S)
                if not link:
                    continue
                k, name = link.groups()
                row = next((r for r in data["workstreams"] if r["ws"] == k), None)
                if not row or k in found:
                    issue("unexpected overview row", k)
                    continue
                found.add(k)
                if unescape(re.sub("<.*?>", "", name)).strip() != row["label"]:
                    issue("display title", k)
                glyph = re.search(r"""aria-label=['"](Working|Idle|Paused|Closed)['"]""", li)
                shown = glyph[1] if glyph else ""
                if row["running"] or row.get("batch_pending"):
                    expected = "Working"
                elif row["policy"] == "Closed":
                    expected = "Closed"
                elif row["policy"] in ("Paused", "Queued", "Snoozed"):
                    expected = "Paused"
                else:
                    expected = "Idle"
                if shown != expected:
                    issue("display state", k)
        for k in {r["ws"] for r in data["workstreams"]} - found:
            issue("missing overview row", k)
        return
    for tr in re.findall(r"<tr\b.*?</tr>", html, re.S):
        link = re.search(r"""href=['"]/?ws-([\w-]+)\.html['"]>(.*?)</a>""", tr, re.S)
        if not link:
            continue
        k, name = link.groups()
        row = next((r for r in data["workstreams"] if r["ws"] == k), None)
        if not row or k in found:
            issue("unexpected overview row", k)
            continue
        found.add(k)
        if unescape(re.sub("<.*?>", "", name)).strip() != row["label"]:
            issue("display title", k)
        status = unescape(re.sub("<.*?>", "", tr.split("</td>")[1])).lower()
        match = re.search(r"(\d+) running", status)
        if (int(match[1]) if match else 0) != row["running"]:
            issue("display running", k)
        if ("batch pending" in status) != row.get("batch_pending", False):
            issue("display batch", k)
        if row["policy"] and row["policy"].lower() not in status and not (
                row["policy"] == "Queued" and "not started" in status):
            issue("display policy", k)
    for k in {r["ws"] for r in data["workstreams"]} - found:
        issue("missing overview row", k)


def detail_goals(page, key, goals, report, issue):
    items = {m["id"]: m["status"] for m in report.get("milestones", [])}
    rows = [unescape(re.sub("<.*?>", " ", tr)) for tr in re.findall(r"<tr.*?</tr>", page, re.S)]
    for goal in goals:
        matches = [r for r in rows if goal["text"] in r and r.split()[:1] == [goal["id"]]]
        linked = [items[mid] for mid in goal.get("ms", []) if mid in items]
        expected = (f"{linked.count('done')} of {len(linked)}" if linked else
                    "No milestones linked" if items else "No milestones yet")
        if len(matches) != 1 or expected not in matches[0]:
            issue("display goal or progress", (key, goal["id"]))


def provider_policy(html, budget, issue):
    names = {"claude_code": "Claude Code", "codex": "Codex", "gemini": "Gemini",
             "claude_gpt_agy": "Claude/GPT (agy)"}
    held = set(budget.get("hold", []))
    for key in held | set(budget.get("policy", {})):
        label = names.get(key, key)
        rows = [r for r in re.findall(r"<tr.*?</tr>", html, re.S) if f"<b>{label}</b>" in r]
        pause = "Paused until " + str(budget.get("holdUntil"))
        if not rows or (key in held and not any(pause in r for r in rows)) or (
                key not in held and any("Paused until " in r for r in rows)):
            issue("provider hold display", key)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--root", type=Path, default=Path.home()/".portfolio",
                        help="settings DB and report directory")
    parser.add_argument("--gov", type=Path, help="separate legacy JSON configuration directory")
    parser.add_argument("--t3", type=Path, default=Path.home()/".t3/userdata/statev2.sqlite")
    parser.add_argument("--desktop", action="store_true", help="also GET local snapshot and overview")
    parser.add_argument("--export", type=Path, help="compare a local normalized /api/snapshot JSON export")
    args = parser.parse_args()
    root, gov = args.root, args.gov or args.root
    db = root/"portfolio.db"
    if args.gov:
        config = json.loads((gov/"portfolio.json").read_text())
    else:
        with read_db(db) as conn:
            config = json.loads(conn.execute("select document from settings where id=1").fetchone()[0])
    streams = config["workstreams"]
    reports = {p.stem: json.loads(p.read_text()) for p in (root/"milestones").glob("*.json")}
    prd = json.loads((gov/"prd.json").read_text()) if (gov/"prd.json").exists() else {}
    findings = []
    def issue(reason, key):
        findings.append((reason, key))
    data = snapshot(db)
    counts = activity(args.t3, streams, issue)
    print("Snapshot", data["ts"], "streams", len(streams), "mapped active runs", sum(counts[0].values()))
    reconcile(data, streams, reports, prd, counts, time.time(), issue)
    pending = batches(gov, time.time(), issue)
    for k in pending - {w["id"] for w in streams}:
        issue("unregistered batch", k)
    if args.export:
        compare(data, json.loads(args.export.read_text()), streams, issue, pending)
    if args.desktop:
        def get(route):
            with urlopen("http://127.0.0.1:8765/"+route, timeout=4) as response:
                return response.read().decode()
        api = json.loads(get("api/snapshot"))
        html = get("portfolio.html")
        if (gov/"budget.json").exists():
            provider_policy(html, json.loads((gov/"budget.json").read_text()), issue)
        compare(data, api, streams, issue, pending)
        for w in streams:
            k = w["id"]
            if not re.fullmatch(r"[a-zA-Z0-9_-]+", k):
                issue("unsafe workstream id", k)
                continue
            page = get("ws-" + k + ".html")
            detail_goals(page, k, prd.get(k, {}).get("goals", []), reports.get(k, {}), issue)
            title = re.search(r"<h1[^>]*>(.*?)</h1>", page, re.S)
            if not title or unescape(title[1]) != w["name"]:
                issue("detail title", k)
            if k in reports:
                try:
                    stamp = report_time(reports[k]["updated"])
                except (ValueError, KeyError, TypeError):
                    continue
                if stamp.strftime("Report updated %a %-d %b, %-I:%M %p PT") not in page:
                    issue("detail report time", k)
            elif "No manager report" not in page:
                issue("detail missing report label", k)
        if api["ts"] == json.loads(get("api/snapshot"))["ts"]:
            overview(html, api, issue)
        else:
            issue("overview changed during capture, retry", "-")
    for reason, key in findings:
        print(reason, key)
    return int(bool(findings))


if __name__ == "__main__":
    sys.exit(main())
