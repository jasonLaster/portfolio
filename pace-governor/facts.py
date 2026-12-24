#!/usr/bin/env python3
"""Collect report figures and check them. python3 -I facts.py
Runs collect/<workstream>.py, writes $PORTFOLIO_DATA/facts/<workstream>.json, appends every
value change to <workstream>.jsonl, then writes checks.json and appends to checks.jsonl when the set
of problems changes. Writes only inside facts/."""
import contextlib
import datetime as dt
import fcntl
import hashlib
import importlib.util
import json
import os
import re
import sys
import time

GOV = os.path.dirname(os.path.realpath(__file__))
sys.path.insert(0, GOV)
import blocks
import ui
sys.path.pop(0)

FACTS = f"{ui.DATA}/facts"
STALE_MINUTES = 30      # a measured figure older than this means its collector stopped working
REPORTED_HOURS = 6      # a typed figure older than this needs a fresh look

def now():
    return dt.datetime.now(ui.PT).isoformat(timespec="seconds")

def age_hours(text):
    """Hours since an ISO or 'YYYY-MM-DD h:mm AM PT' time; None if unreadable."""
    text = str(text or "").strip()
    try:
        when = dt.datetime.strptime(text.replace(" PT", ""), "%Y-%m-%d %I:%M %p").replace(tzinfo=ui.PT)
    except ValueError:
        try:
            when = dt.datetime.fromisoformat(text.replace("Z", "+00:00"))
        except ValueError:
            return None
    if not when.tzinfo:
        return None
    return (time.time() - when.timestamp()) / 3600

def write(path, data):
    with open(path + ".tmp", "w") as handle:
        json.dump(data, handle, indent=1)
    os.replace(path + ".tmp", path)

def append(path, line):
    with open(path, "a") as handle:
        handle.write(json.dumps(line) + "\n")

def digest(files):
    if not files:
        return None
    total = hashlib.sha256()
    for path in files:
        with open(path, "rb") as handle:
            total.update(handle.read())
    return total.hexdigest()[:16]

def collectors():
    folder = os.path.join(GOV, "collect")
    return sorted(name[:-3] for name in os.listdir(folder) if name.endswith(".py")) if os.path.isdir(folder) else []

def load(ws):
    spec = importlib.util.spec_from_file_location("collect_" + ws, os.path.join(GOV, "collect", ws + ".py"))
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module

def refresh(ws):
    path = f"{FACTS}/{ws}.json"
    before = ui.read_json(path)
    old = before.get("facts") or {}
    try:
        module = load(ws)
        found = module.collect({"view": ui.view(ws), "milestones": ui.milestones(ws), "cache": f"{FACTS}/cache"})
        stamp = now()
        for key, fact in found.items():
            fact["sha256"] = digest(fact.pop("files", []))
            fact["observedAt"] = stamp
            previous = old.get(key)
            changed = previous is None or previous["value"] != fact["value"] or previous["kind"] != fact["kind"]
            fact["changedAt"] = stamp if changed else previous["changedAt"]
            if changed:
                append(f"{FACTS}/{ws}.jsonl", {"at": stamp, "key": key, "from": previous and previous["value"],
                                               "to": fact["value"], "kind": fact["kind"], "source": fact["source"]})
        for key in set(old) - set(found):
            append(f"{FACTS}/{ws}.jsonl", {"at": stamp, "key": key, "from": old[key]["value"], "to": None})
        write(path, {"collectedAt": stamp, "error": None, "mentions": getattr(module, "MENTIONS", []), "facts": found})
    except Exception as error:
        # Keep the last good figures; the page and the check say the collector is failing.
        write(path, dict(before, error=f"{type(error).__name__}: {error}"[:400], facts=old))

# ---------------------------------------------------------------- checks

TYPED = re.compile(r"(?<![\w{.])\.?\d[\d,.]*")
EXEMPT = re.compile(r"\{[\w.]+\}|\b[Ww]aves? \d+(?:\s*(?:-|to|and)\s*\d+)?|\b\d{1,2} (?:to \d{1,2} )?(?:Jan|Feb|Mar|Apr|May|Jun|Jul|Aug|Sep|Oct|Nov|Dec)\b|\bv\d\b|\bunder \d+%")

def view_texts(view):
    for where, text in (("line", view.get("line")), ("lead", view.get("lead")),
                        ("health reason", (view.get("health") or {}).get("reason")),
                        ("error note", (view.get("errors") or {}).get("note")),
                        ("field note", (view.get("fields") or {}).get("note")),
                        ("readers", (view.get("fields") or {}).get("readers"))):
        if text:
            yield where, text
    for where, many in (("milestone name", (view.get("names") or {}).values()), ("risk", view.get("risks") or []),
                        ("field date", [(view.get("fields") or {}).get("when")]),
                        ("health label", [(view.get("health") or {}).get("label")]), ("subhead", [view.get("sub")]),
                        ("handed-on item", [a.get("text") for a in view.get("after") or []]),
                        ("change", [c.get("text") for c in view.get("changes") or []]),
                        ("ask", [a.get(k) for a in view.get("asks") or [] for k in ("text", "detail", "note")])):
        for text in many:
            if text:
                yield where, text

def report_texts(milestones):
    """The parts of a manager report that describe the present; history is left alone."""
    ex = milestones.get("exec") or {}
    for where, value in (("summary", milestones.get("summary")), ("now", ex.get("now")), ("left", ex.get("left")),
                         ("stats", list((milestones.get("stats") or {}).values())), ("risks", milestones.get("risks"))):
        for text in value if isinstance(value, list) else [value]:
            if text:
                yield where, str(text)

def closed(ws):
    """A closed workstream's typed figures are its final ones; nobody is left to type them again."""
    streams = ui.read_json(os.path.join(GOV, "portfolio.json")).get("workstreams") or []
    return any(w.get("id") == ws and w.get("closed") for w in streams)

def check_stream(ws):
    out = []

    def add(level, text):
        out.append({"level": level, "ws": ws, "text": text})

    data, view, report = ui.read_json(f"{FACTS}/{ws}.json"), ui.view(ws), ui.milestones(ws)
    facts = data.get("facts") or {}
    if data.get("error"):
        add("fail", f"The figure collector failed, so figures are from its last good run: {data['error']}")
    for key, fact in facts.items():
        age = age_hours(fact.get("observedAt"))
        if age is None:
            add("fail", f"{key} has no readable time of reading")
        elif age * 60 > STALE_MINUTES:
            add("fail", f"{key} has not been re-read for {age * 60:.0f} minutes")
        if fact.get("warn"):
            add("fail", fact["warn"])
        if fact["kind"] == "reported" and not fact.get("at") and not fact.get("sha256"):
            add("fail", f"{key} was typed with no time")
        if fact["kind"] == "reported" and fact.get("at"):
            typed = age_hours(fact["at"])
            if typed is None:
                add("fail", f"{key} has an unreadable reported time")
            elif typed > REPORTED_HOURS and not closed(ws):
                add("warn", f"{key} was typed in {typed:.0f} hours ago and has no script behind it")
    for where, text in view_texts(view):
        for name in re.findall(r"\{([\w.]+)\}", text):
            if name not in facts:
                add("fail", f"The {where} text asks for '{name}', which no collector provides")
        typed = TYPED.findall(EXEMPT.sub(" ", text))
        if typed:
            add("warn", f"The {where} text has typed numbers ({', '.join(typed[:4])}); use a figure name")
    for where, text, digits in blocks.texts(view.get("blocks") or []):
        for name in re.findall(r"\{([\w.]+)\}", text):
            if name not in facts:
                add("fail", f"The {where} text asks for '{name}', which no collector provides")
        typed = TYPED.findall(EXEMPT.sub(" ", text)) if digits else []
        if typed:
            add("warn", f"The {where} text has typed numbers ({', '.join(typed[:4])}); use a figure name")
    for name in blocks.keys(view.get("blocks") or []):
        if name not in facts:
            add("fail", f"A picture asks for '{name}', which no collector provides")
    for key, pattern in data.get("mentions") or []:
        fact = facts.get(key)
        for where, text in report_texts(report):
            for found in re.findall(pattern, text):
                if fact and int(found.replace(",", "")) != fact["value"]:
                    add("fail", f"The manager's {where} says {found} for {key}; the figure is {fact['value']:,}")
    value = lambda key: (facts.get(key) or {}).get("value")
    if value("trials.queued") is not None and value("trials.queued") < 0:
        add("fail", "More trials are reported live than the export would release")
    if value("spend.spent") is not None:
        if (value("spend.auditInFiles") or 0) > value("spend.spent"):
            add("fail", "Audit costs in the files already exceed the reported total spend")
        if value("spend.spent") > value("spend.cap"):
            add("fail", "Spend is over the cap")
    if value("code.behind"):
        add("warn", "The release script has changed upstream since the collector's checkout; update it")
    changed = [k for k, v in ((view.get("health") or {}).get("basedOn") or {}).items() if value(k) != v]
    if changed:
        add("warn", f"The health judgment was made on different figures ({', '.join(changed)}); review it")
    behind = age_hours(view.get("asOf"))
    newer = age_hours(report.get("updated"))
    if behind is not None and newer is not None and behind - newer > 3:
        add("warn", f"Summary text is {behind - newer:.0f} hours older than the manager's report")
    return out

def check_overview():
    out = []

    def add(level, ws, text):
        out.append({"level": level, "ws": ws, "text": text})

    quota = ui.quota(GOV)
    if len(quota) < 4:
        add("fail", "overview", f"Only {len(quota)} of 4 quota readings could be read from the pace report")
    for row in quota:
        if row["risk"] == "Unknown":
            add("warn", "overview", f"{row['name']} quota: {row['detail'] or 'no current reading'}")
    try:
        age = (time.time() - os.path.getmtime(os.path.join(GOV, "report.html"))) / 60
    except OSError:
        add("fail", "overview", "The pace report is missing")
    else:
        if age > 20:
            add("fail", "overview", f"The pace report is {age:.0f} minutes old")
    try:
        with open(os.path.join(GOV, "portfolio.json")) as handle:
            streams = json.load(handle)["workstreams"]
    except (OSError, ValueError, KeyError):
        add("fail", "overview", "portfolio.json could not be read")
        return out
    for w in streams:
        if w.get("closed") or w.get("paused") or w.get("pending") or w.get("snoozedUntil") or w["id"] == "other":
            continue
        report = ui.milestones(w["id"])
        hours = age_hours(report.get("updated") or (report.get("exec") or w.get("exec") or {}).get("asOf"))
        if hours is None:
            add("warn", w["id"], f"{w['name']} has no dated report")
        elif hours > 6:
            add("warn", w["id"], f"{w['name']}'s report is {hours:.0f} hours old")
    return out

def check():
    problems = check_overview()
    for ws in collectors():
        problems += check_stream(ws)
    result = {"checkedAt": now(), "problems": problems}
    path = f"{FACTS}/checks.json"
    before = ui.read_json(path).get("problems")
    write(path, result)
    shape = lambda items: sorted((p["level"], p["ws"], re.sub(r"\d+", "#", p["text"])) for p in items or [])
    if before is None or shape(before) != shape(problems):
        append(f"{FACTS}/checks.jsonl", result)
    return result

@contextlib.contextmanager
def exclusive():
    """One run at a time: the app's loop and managers both call this, and they share files."""
    with open(f"{FACTS}/.lock", "w") as handle:
        fcntl.flock(handle, fcntl.LOCK_EX)
        yield

def main():
    os.makedirs(FACTS, exist_ok=True)
    with exclusive():
        for ws in collectors():
            refresh(ws)
        result = check()
    for p in result["problems"]:
        print(p["level"].upper(), p["ws"], "-", p["text"])
    print(len(result["problems"]), "problem(s)")
    return 1 if any(p["level"] == "fail" for p in result["problems"]) else 0

if __name__ == "__main__":
    sys.exit(main())
