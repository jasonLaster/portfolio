"""Explicit, externally pinned exceptions for legacy Markdown action history."""
from collections import Counter
from datetime import datetime
import json
import os
from pathlib import Path
import stat

import action_log as log


def require(ok, reason):
    if not ok:
        raise ValueError(reason)


def identities(db, actions):
    records = db.execute("SELECT rowid, * FROM actions ORDER BY rowid").fetchall()
    require([tuple(r[1:]) for r in records] ==
            [tuple(a[k] for k in log.FIELDS) for a in actions], "Action history changed")
    return [r[0] for r in records]


def propose(data, actions, ids):
    """Candidates are never authority. Only a complete unique assignment is reviewable."""
    require(len(ids) == len(actions) == len(set(ids)), "Invalid row identities")
    occurrences = list(log.decisions(data))
    tagged = Counter(text for _, _, text in occurrences if text.startswith("["))
    free = set()
    for i, row in enumerate(actions):
        text = f"[{row['kind']}/{row['ws']}] {row['summary']}"
        if row["reason"]:
            text += " Why: " + row["reason"]
        if tagged[text]:
            tagged[text] -= 1
        else:
            free.add(i)
    require(not any(tagged.values()), "Unmatched tagged decision")
    counts = Counter(t for _, _, t in occurrences if not t.startswith("["))
    bindings = []
    for ordinal, (end, _, text) in enumerate(occurrences, 1):
        if text.startswith("["):
            continue
        standard = [i for i in free if actions[i]["kind"] in ("note", "wake")
                    and actions[i]["summary"] == text]
        if standard:
            free.remove(min(standard))
            continue
        # Count candidates across the *entire* history, even reserved rows.
        # The sole permitted non-exact shape is the old 600-character writer.
        choices = [i for i, row in enumerate(actions) if row["summary"] == text
                   or (len(text) > 600 and row["summary"] == text[:600])]
        require(counts[text] == 1 and len(choices) == 1 and choices[0] in free,
                "Missing, ambiguous or reused legacy candidate")
        i = choices[0]
        free.remove(i)
        row = actions[i]
        start = data.rfind(b"\n", 0, end-1) + 1
        bindings.append(dict(
            occurrence=ordinal, line=data.count(b"\n", 0, start)+1, start=start, end=end,
            line_sha256=log.digest(data[start:end]), characters=len(text),
            rowid=ids[i], row_number=i+1, row_sha256=log.signature(row),
            summary_characters=len(row["summary"]),
            match="exact" if row["summary"] == text else "legacy-600",
            reviewed=False,
        ))
    require(len(bindings) == log.unmatched(data, actions), "Incomplete historical coverage")
    return dict(schema=1, decisions=log.cursor(data), action_count=len(actions),
                history_sha256=log.signature(list(zip(ids, actions))), bindings=bindings,
                reviewer=None, reviewed_at=None)


def unique_keys(pairs):
    result = dict(pairs)
    require(len(result) == len(pairs), "Duplicate review keys")
    return result


def verify(reference, data, actions, ids):
    path, pin = reference
    info = Path(path).lstat()
    require(stat.S_ISREG(info.st_mode) and info.st_nlink == 1 and not info.st_mode & 0o077
            and info.st_uid == os.getuid(), "Review file must be private")
    with os.fdopen(os.open(path, os.O_RDONLY | os.O_NOFOLLOW), "rb") as src:
        require(os.path.samestat(info, os.fstat(src.fileno())), "Review changed")
        raw = src.read()
    require(log.digest(raw) == pin, "Invalid external review digest")
    review = json.loads(raw, object_pairs_hook=unique_keys)
    expected = propose(data, actions, ids)
    require(expected["bindings"], "Review supplied without exceptions")
    reviewer, stamp = review.get("reviewer"), review.get("reviewed_at")
    require(isinstance(reviewer, str) and reviewer.strip() and isinstance(stamp, str),
            "Missing review attribution")
    datetime.strptime(stamp, "%Y-%m-%dT%H:%M:%SZ")
    expected.update(reviewer=reviewer, reviewed_at=stamp)
    for binding in expected["bindings"]:
        binding["reviewed"] = True
    require(json.dumps(review, sort_keys=True) == json.dumps(expected, sort_keys=True),
            "Unreviewed, modified or stale mapping")
    return dict(sha256=pin, occurrences=len(expected["bindings"]),
                history_sha256=expected["history_sha256"], decisions=expected["decisions"])
