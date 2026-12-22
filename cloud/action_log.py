"""Local recovery and reader projection for encrypted action operations."""
from collections import Counter
from contextlib import closing
from datetime import datetime
from html import escape, unescape
import hashlib
import json
import os
import re
import sqlite3
import tempfile
import time
from zoneinfo import ZoneInfo

FIELDS = ("ts", "kind", "ws", "summary", "reason", "dir", "by")


def digest(data):
    return hashlib.sha256(data).hexdigest()


def rows(db):
    db.row_factory = sqlite3.Row
    return [dict(r) for r in db.execute("SELECT * FROM actions ORDER BY rowid")]


def markdown(path):
    if path.is_symlink():
        raise ValueError("Unsafe decisions path")
    return path.read_bytes() if path.exists() else b""


def prepare(root, gov, fields):
    if set(fields) != set(FIELDS[1:]) or any(
        not isinstance(v, str) or any(c in v for c in "\r\n\0") for v in fields.values()
    ):
        raise ValueError("Use single-line action fields")
    with closing(sqlite3.connect((root / "portfolio.db").as_uri()+"?mode=ro", uri=True)) as db:
        prior = rows(db)
    before = markdown(gov / "decisions.md")
    if before and not before.endswith(b"\n"):
        raise ValueError("Incomplete decision line")
    row = dict(ts=int(time.time()), **fields)
    return dict(root=str(root.resolve()), gov=str(gov.resolve()), row=row,
                count=len(prior), baseline=signature(prior), markdown=digest(before))


def signature(records):
    return digest(json.dumps(records, sort_keys=True).encode())


def clock(row):
    return datetime.fromtimestamp(row["ts"], ZoneInfo("America/Los_Angeles"))


def extend(state, intent):
    actions = state["rows"]["actions"]
    if signature(actions) != intent["baseline"]:
        raise RuntimeError("Local actions differ from the pinned head")
    row = intent["row"]
    actions.append(row)
    html = state["files"]["changelog.html"]
    body = re.search(r"<body\b[^>]*>", html, re.I)
    if not body:
        raise ValueError("Missing changelog body")
    header = re.search(r"</header>", html, re.I)
    cut = header.end() if header else body.end()
    stamp = clock(row)
    label = next((w["label"] for w in state["view"]["workstreams"] if w["ws"] == row["ws"]), row["ws"])
    who = "You decided" if row["by"] == "owner" else "I decided"
    meta = " · ".join(filter(None, [label, row["kind"], who, row["reason"]]))
    summary = escape(row["summary"])
    entry = (f"<h2>{stamp:%A %-d %B}</h2><div class='act'><span class='at'>{stamp:%-I:%M %p} PT</span>"
             f"<div><div title='{summary}'>{summary}</div><div class='dim'>{escape(meta)}</div></div></div>")
    state["files"]["changelog.html"] = html[:cut] + entry + html[cut:].replace(
        "<p class='dim'>Nothing logged yet.</p>", "", 1)


def guard(previous, state):
    accepted = previous["rows"]["actions"]
    current = state["rows"]["actions"]
    if current[:len(accepted)] != accepted:
        raise RuntimeError("Publication would rewrite accepted actions")
    titles = re.findall(r"""<div title=(['"])(.*?)\1>""", state["files"]["changelog.html"], re.S)
    if Counter(unescape(v) for _, v in titles) != Counter(r["summary"] for r in current):
        raise RuntimeError("Regenerate the changelog before publishing")


def project(root, gov, intent):
    if (str(root.resolve()), str(gov.resolve())) != (intent["root"], intent["gov"]):
        raise RuntimeError("Action projection destination changed")
    row, n = intent["row"], intent["count"]
    with closing(sqlite3.connect((root / "portfolio.db").as_uri()+"?mode=rw", uri=True)) as db, db:
        db.execute("PRAGMA synchronous=FULL")
        db.execute("BEGIN IMMEDIATE")
        current = rows(db)
        if signature(current[:n]) != intent["baseline"]:
            raise RuntimeError("Local action history changed")
        if len(current) == n:
            db.execute("INSERT INTO actions VALUES (?,?,?,?,?,?,?)", tuple(row[k] for k in FIELDS))
        elif current[n] != row:
            raise RuntimeError("Conflicting local action at projection position")
    project_markdown(gov / "decisions.md", intent)


def project_markdown(path, intent):
    row = intent["row"]
    line = (f"- {clock(row):%-I:%M %p} PT · [{row['kind']}/{row['ws']}] {row['summary']}"
            + (" Why: " + row["reason"] if row["reason"] else "") + "\n").encode()
    before = markdown(path)
    if before.endswith(line) and digest(before[:-len(line)]) == intent["markdown"]:
        return
    if digest(before) != intent["markdown"]:
        raise RuntimeError("Decisions changed during projection")
    with tempfile.NamedTemporaryFile(dir=path.parent, delete=False) as out:
        try:
            out.write(before + line)
            out.flush()
            os.fsync(out.fileno())
            if markdown(path) != before:
                raise RuntimeError("Concurrent decision edit")
            os.replace(out.name, path)
        finally:
            if os.path.exists(out.name):
                os.unlink(out.name)
    fd = os.open(path.parent, os.O_RDONLY)
    try:
        os.fsync(fd)
    finally:
        os.close(fd)
