"""Offline materialization of a verified Portfolio packet. Never install or launch it."""
import argparse
from contextlib import closing
import hashlib
import json
import os
from pathlib import Path
import re
import shutil
import sqlite3
import tempfile

from restore import download_packet
from gate import membership

MILESTONE = "ws text, id text, name text, status text, est_hours real, basis text, updated text"
SCHEMA = {
    "snapshots": "ts integer, ws text, priority integer, state text, running integer, open_threads integer, "
                 "run_h24 real, run_h7 real, commits7 integer, done integer, total integer, eta_hours real",
    "actions": "ts integer, kind text, ws text, summary text, reason text, dir text, by text",
    "milestones": MILESTONE + ", primary key(ws,id)",
    "milestones_history": MILESTONE + ", removed_ts integer",
    "settings": "id integer primary key, document text",
}
SOURCES = {"portfolio.json", "prd.json", "budget.json", "history.jsonl", "portfolio.html",
           "report.html", "changelog.html", "schedule.html"}
EXCLUDED = ["decisions.md", "owner-answers.jsonl", "batch-markers.json", "portfolio-notes.html",
            "cost.json", "external batch results", "thread database", "provider logs", "Git checkout",
            "credentials", "original file timestamps and permissions"]


def validate(state):
    rows, files, view = state["rows"], state["files"], state["view"]
    if set(state) - {"rows", "files", "view", "quota", "pages"}:
        raise ValueError("Unsupported packet fields")
    if set(rows) - SCHEMA.keys() or not {"actions", "snapshots", "milestones"} <= rows.keys():
        raise ValueError("Unsupported database schema")
    for name in files:
        if name not in SOURCES and not re.fullmatch(r"ws-[a-z0-9_-]+\.html|milestones/[\w.-]+\.json", name):
            raise ValueError("Unexpected file path")
        if name.endswith(".json"):
            json.loads(files[name])
    for name in state.get("pages", {}):
        if name not in files or not name.endswith(".html"):
            raise ValueError("Unexpected page path")
    for row in rows.get("settings", []):
        json.loads(row["document"])
    samples = files["history.jsonl"].splitlines()
    if not samples or json.loads(samples[-1]) != state["quota"]:
        raise ValueError("Quota mismatch")
    for line in samples:
        if not isinstance(json.loads(line), dict):
            raise ValueError("Invalid history sample")
    latest = max(r["ts"] for r in rows["snapshots"])
    current = [r for r in rows["snapshots"] if r["ts"] == latest]
    streams = view["workstreams"]
    if (latest != view["ts"] or not streams or len(streams) != len(current)
            or len({w["ws"] for w in streams}) != len(current)
            or any(not re.fullmatch("[a-z0-9_-]+", w["ws"]) or
                   {k: w[k] for k in current[0]} not in current for w in streams)):
        raise ValueError("Snapshot mismatch")
    membership(state, {w["ws"] for w in streams if w["total"] is None and w["done"] is None})
    return len(samples)


def write_database(path, rows):
    with closing(sqlite3.connect(path)) as db, db:
        for table, records in rows.items():
            db.execute(f"CREATE TABLE {table} ({SCHEMA[table]})")
            columns = [r[1] for r in db.execute(f"PRAGMA table_info({table})")]
            if any(set(row) != set(columns) for row in records):
                raise ValueError("Unexpected column set")
            db.executemany(f"INSERT INTO {table} VALUES ({','.join('?' for _ in columns)})",
                           ([row[c] for c in columns] for row in records))
        db.execute("CREATE INDEX snap_ws ON snapshots(ws, ts)")
    path.chmod(0o600)


def read_database(path):
    with closing(sqlite3.connect(path.as_uri() + "?mode=ro&immutable=1", uri=True)) as db:
        if db.execute("pragma integrity_check").fetchall() != [("ok",)]:
            raise ValueError("SQL integrity check failed")
        db.row_factory = sqlite3.Row
        tables = {r[0] for r in db.execute("select name from sqlite_master where type='table'")}
        if tables - SCHEMA.keys():
            raise ValueError("Unexpected table")
        return {t: [dict(r) for r in db.execute(f"select * from {t} order by rowid")] for t in tables}


def directories(root, layout):
    if layout not in ("split", "standalone"):
        raise ValueError("Unknown layout")
    db = root / "portfolio"
    return db, root / "pace-governor" if layout == "split" else db


def reopen(root):
    """Read only the reconstructed files, without running the collector."""
    db, gov = directories(root, "split" if (root / "pace-governor").is_dir() else "standalone")
    files = {p.name: p.read_bytes().decode() for p in gov.iterdir() if p.is_file() and p.name != "portfolio.db"}
    files.update({"milestones/" + p.name: p.read_bytes().decode() for p in (db / "milestones").glob("*.json")})
    reader = root / "reader"
    result = dict(rows=read_database(db / "portfolio.db"), files=files,
                  view=json.loads((reader / "view.json").read_bytes()),
                  quota=json.loads((reader / "quota.json").read_bytes()))
    if (reader / "pages").exists():
        result["pages"] = {p.name: p.read_bytes().decode() for p in (reader / "pages").iterdir()}
    validate(result)
    # Re-project only fields that have a recovered source. Keep the captured
    # group, policy, batch status and display order, which SQL cannot supply.
    view = result["view"]
    latest = {row["ws"]: row for row in result["rows"]["snapshots"] if row["ts"] == view["ts"]}
    for stream in view["workstreams"]:
        stream.update(latest[stream["ws"]])
    if view["milestones"] != result["rows"]["milestones"]:
        raise ValueError("Milestone order or values differ")
    view["milestones"] = result["rows"]["milestones"]
    result["quota"] = json.loads(files["history.jsonl"].splitlines()[-1])
    return result


def store(path, text):
    path.parent.mkdir(parents=True, exist_ok=True, mode=0o700)
    with path.open("xb") as f:
        os.fchmod(f.fileno(), 0o600)
        f.write(text.encode())


def materialize(parent, packet, layout):
    state, metadata = packet
    samples = validate(state)
    parent = Path(parent).resolve(strict=True)
    home = Path.home()
    for excluded in (home / ".onco-modal", home / ".portfolio", home / ".portfolio-cloud",
                     Path(__file__).resolve().parents[1]):
        if parent.is_relative_to(excluded.resolve()):
            raise ValueError("Use a parent outside the checkout and local installation")
    # mkdtemp reserves a fresh 0700 child, including on concurrent retries.
    root = Path(tempfile.mkdtemp(prefix="portfolio-recovery-", dir=parent))
    try:
        db, gov = directories(root, layout)
        db.mkdir(mode=0o700)
        if gov != db:
            gov.mkdir(mode=0o700)
        write_database(db / "portfolio.db", state["rows"])
        for name, text in state["files"].items():
            store((db if name.startswith("milestones/") else gov) / name, text)
        reader = root / "reader"
        for key in ("view", "quota"):
            store(reader / (key + ".json"), json.dumps(state[key], allow_nan=False))
        if "pages" in state:
            (reader / "pages").mkdir(mode=0o700)
            for name, text in state["pages"].items():
                store(reader / "pages" / name, text)
        if reopen(root) != state:
            raise ValueError("Restored rows or files differ from packet")
        expected = SOURCES.copy()
        for w in state["view"]["workstreams"]:
            expected.update(["milestones/" + w["ws"] + ".json", "ws-" + w["ws"] + ".html"])
        files = state["files"]
        hashes = {str(p.relative_to(root)): hashlib.sha256(p.read_bytes()).hexdigest()
                  for p in root.rglob("*") if p.is_file()}
        manifest = dict(metadata, layout=layout, status="verified", history_samples=samples,
                        counts={t: len(v) for t, v in state["rows"].items()},
                        absent_tables=sorted(SCHEMA.keys() - state["rows"].keys()),
                        absent_files=sorted(expected - files.keys()),
                        absent_page_overrides=sorted(n for n in expected if n.endswith(".html")
                            and n != "changelog.html" and n not in state.get("pages", {})),
                        not_captured=EXCLUDED, sha256=hashes)
        # A killed process may leave a private partial directory. Only the final
        # rename marks a verified restore. Retries always start in another child.
        store(root / ".pending", json.dumps(manifest, indent=2))
        (root / ".pending").rename(root / "manifest.json")
        return root
    except BaseException:
        shutil.rmtree(root)
        raise


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--parent", type=Path, required=True)
    parser.add_argument("--layout", choices=["split","standalone"], required=True)
    args = parser.parse_args()
    os.umask(0o077)
    try:
        recovered = materialize(args.parent, download_packet(), args.layout)
    except Exception as error:
        raise SystemExit(f"Recovery failed ({type(error).__name__}). No verified output.") from None
    print("Verified recovery:", recovered.name)
