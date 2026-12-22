"""Local state for the standalone distribution."""
import json
from contextlib import closing
import maintenance
import os
from pathlib import Path
import re
import sqlite3
import sys
import time

os.environ["TZ"] = "America/Los_Angeles"
time.tzset()
ROOT = Path(os.environ.get("PORTFOLIO_HOME", "~/.portfolio")).expanduser().resolve()
ROOT.mkdir(mode=0o700, parents=True, exist_ok=True)
GOV = str(Path(os.environ.get("PORTFOLIO_REPORTS", ROOT)).expanduser().resolve())
DB = str(ROOT / "portfolio.db")
CODE = Path(__file__).resolve().parent
LIVE = os.environ.get("PORTFOLIO_LIVE") == "1"


def config():
    if Path(GOV) != ROOT:
        return json.loads((Path(GOV) / "portfolio.json").read_text())
    if Path(DB).exists():
        with closing(sqlite3.connect(Path(DB).as_uri()+"?mode=ro", uri=True)) as db:
            tables = {r[0] for r in db.execute("select name from sqlite_master where type='table'")}
            if {"settings","actions"} <= tables:
                row = db.execute("SELECT document FROM settings WHERE id=1").fetchone()
                return json.loads(row[0]) if row else dict(env="",asOf="unconfigured",workstreams=[])
    with maintenance.producer(ROOT), closing(sqlite3.connect(DB)) as db, db:
        db.execute("CREATE TABLE IF NOT EXISTS settings(id INTEGER PRIMARY KEY, document TEXT)")
        db.execute("CREATE TABLE IF NOT EXISTS actions(ts integer, kind text, ws text, summary text, reason text, dir text, by text)")
        row = db.execute("SELECT document FROM settings WHERE id=1").fetchone()
    return json.loads(row[0]) if row else dict(env="", asOf="unconfigured", workstreams=[])


def threads():
    if LIVE:
        path = Path.home() / ".t3/userdata/statev2.sqlite"
        return sqlite3.connect(path.as_uri() + "?mode=ro", uri=True, timeout=10)
    db = sqlite3.connect(":memory:")
    db.executescript("""
        CREATE TABLE orchestration_v2_projection_threads
          (thread_id,title,payload_json,updated_at,deleted_at,archived_at);
        CREATE TABLE orchestration_v2_projection_runs
          (thread_id,status,requested_at,completed_at,provider_instance_id,payload_json);
    """)
    return db


@maintenance.producer(ROOT)
def configure(document):
    if Path(GOV) != ROOT:
        raise ValueError("Split settings are managed in portfolio.json")
    seen = set()
    for w in document["workstreams"]:
        key = w["id"]
        if not re.fullmatch("[a-z][a-z0-9_-]*", key) or key in seen:
            raise ValueError("Workstream ids must be unique and start with a lowercase letter, followed by lowercase letters, digits, underscores or hyphens")
        seen.add(key)
        if not isinstance(w["priority"], int) or not isinstance(w["name"], str):
            raise ValueError("Expected integer priority and string name")
        for field in ("groups", "titles", "facts", "managers"):
            w.setdefault(field, [])
        for field in ("goal", "brief"):
            w.setdefault(field, "")
        w.setdefault("proposed", w["priority"])
        w.setdefault("git", "(?!)")
        for pattern in [w["git"], *w["titles"]]:
            re.compile(pattern)
    document.setdefault("env", "")
    document.setdefault("asOf", time.strftime("%Y-%m-%d"))
    config()
    with closing(sqlite3.connect(DB)) as db, db:
        db.execute("INSERT OR REPLACE INTO settings VALUES (1, ?)", (json.dumps(document),))


if __name__ == "__main__":
    configure(json.loads(Path(sys.argv[1]).read_text()))
