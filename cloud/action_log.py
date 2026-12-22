"""Local recovery and reader projection for encrypted action operations."""
from collections import Counter
from contextlib import closing
from datetime import datetime, timedelta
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
                count=len(prior), baseline=signature(prior), markdown=digest(before), length=len(before))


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
    if "source" not in intent:
        project_markdown(gov / "decisions.md", intent)


def project_markdown(path, intent):
    row = intent["row"]
    line = (f"- {clock(row):%-I:%M %p} PT · [{row['kind']}/{row['ws']}] {row['summary']}"
            + (" Why: " + row["reason"] if row["reason"] else "") + "\n").encode()
    before = markdown(path)
    offset = intent.get("length", len(before))
    if "length" not in intent and before.endswith(line) and digest(before[:-len(line)]) == intent["markdown"]:
        return  # Legacy journal without an offset.
    if digest(before[:offset]) != intent["markdown"]:
        raise RuntimeError("Decisions changed during projection")
    if before[offset:].startswith(line):
        return
    with tempfile.NamedTemporaryFile(dir=path.parent, delete=False) as out:
        try:
            out.write(before[:offset] + line + before[offset:])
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


def decisions(data):
    """Return complete decision lines with their end byte offsets."""
    offset = 0
    for line in data.splitlines(keepends=True):
        offset += len(line)
        if not line.endswith(b"\n"):
            raise ValueError("Incomplete decisions file")
        match = re.fullmatch(r"- (\d{1,2}:\d\d [AP]M) PT · (.+)", line.decode().strip())
        if match:
            yield offset, match[1], match[2]


def cursor(data):
    return dict(size=len(data), digest=digest(data))


def verify_prefix(data, position):
    if cursor(data[:position["size"]]) != position:
        raise RuntimeError("Decision history changed. Reconcile before importing.")


def activate(marker, location):
    with tempfile.NamedTemporaryFile(dir=marker.parent, mode="w", delete=False) as out:
        try:
            json.dump(location, out)
            out.flush()
            os.fsync(out.fileno())
            os.link(out.name, marker)
        finally:
            os.unlink(out.name)
    fd = os.open(marker.parent, os.O_RDONLY)
    try:
        os.fsync(fd)
    finally:
        os.close(fd)


def baseline(root, gov, accepted, review=None):
    with closing(sqlite3.connect((root / "portfolio.db").as_uri()+"?mode=ro", uri=True)) as db:
        if rows(db) != accepted:
            raise RuntimeError("Publish and verify local actions before activation")
        data = markdown(gov / "decisions.md")
        if review is not None:
            import history_review
            audit = history_review.verify(review, data, accepted, history_review.identities(db, accepted))
            return dict(cursor(data), review=audit)
    if unmatched(data, accepted):
        raise RuntimeError("Unmatched historical decisions. Review exact occurrences before activation.")
    return cursor(data)


def unmatched(data, accepted):
    # Consume tagged direct records first. A single SQL row cannot account
    # for both a direct decision and an untagged historical import.
    tagged = Counter()
    imported = Counter()
    for _, _, text in decisions(data):
        if text.startswith("["):
            tagged[text] += 1
        else:
            imported[text] += 1
    for row in accepted:
        text = f"[{row['kind']}/{row['ws']}] {row['summary']}"
        if row["reason"]:
            text += " Why: " + row["reason"]
        if tagged[text]:
            tagged[text] -= 1
        elif row["kind"] in ("note", "wake") and imported[row["summary"]]:
            imported[row["summary"]] -= 1
    return sum(tagged.values()) + sum(imported.values())


def next_import(data, position, stream):
    verify_prefix(data, position)
    start = position["size"]
    for end, stamp, summary in decisions(data[start:]):
        if summary.startswith("["):
            continue
        prefix = cursor(data[:start+end])
        # Every occurrence has a distinct source prefix, including identical lines.
        identity = digest(b"portfolio-import-v1:" + prefix["digest"].encode())
        now = datetime.now(ZoneInfo("America/Los_Angeles"))
        parsed = datetime.strptime(stamp, "%I:%M %p")
        when = now.replace(hour=parsed.hour, minute=parsed.minute, second=0, microsecond=0)
        if when.timestamp() > now.timestamp()+60:
            when -= timedelta(days=1)
        fields = dict(kind="wake" if "wake" in summary else "note", ws=stream,
                      summary=summary, reason="", dir="", by="governor")
        return identity, fields, dict(position=prefix, ts=int(when.timestamp()))
