"""Read-only reconciliation of a split Mac against one private recovery."""

import argparse
import hashlib
import json
import os
import re
import shutil
import sqlite3
import stat
import tempfile
import time
import urllib.request
from collections import Counter
from contextlib import closing
from pathlib import Path

import action_log
import history_review
import recover
import restore

REQUIRED = {"decisions.md", "cost.json", "portfolio-notes.html", "batch-markers.json"}
OPTIONAL = {"owner-answers.jsonl"}
SIDECARS = REQUIRED | OPTIONAL
DEPENDENCIES = [
    "Local collector, direct action log and manager file writers",
    "Owner-answer endpoint, report jobs, quota sampler and scheduled publisher",
    "Publisher ownership, pending operation and credential custody",
    "External batch markers/results (configuration only is captured)",
    "Thread database, traces, provider logs, usage tools and Git repository",
    "Watcher webhook, trigger, compliance state, schedules and automation configuration",
    "Installed code, rules, report rubric and manager instructions",
]
SENSITIVE = re.compile(
    rb"-----BEGIN [A-Z ]*PRIVATE KEY|\bBearer\s+[a-z0-9._~-]{16,}|"
    rb"\b(?:sk-|gh[pousr]_|github_pat_|xox[baprs]-)[a-z0-9_-]{16,}|"
    rb"(?:api[_-]?key|password|secret|access[_-]?token|authorization|webhook)[\"']?\s*[:=]\s*[\"']?[^\s,}]{6,}|"
    rb"https?://[^/\s]+:[^/\s]+@|hooks\.slack\.com/services/",
    re.I,
)


class Stop(ValueError):
    """Fixed failure label suitable for aggregate reporting."""


def require(condition, reason):
    if not condition:
        raise Stop(reason)


def digest(data):
    return hashlib.sha256(data).hexdigest()


def regular(path):
    info = path.lstat()
    require(stat.S_ISREG(info.st_mode) and info.st_nlink == 1, "unsafe file")
    return info.st_dev, info.st_ino, info.st_size, info.st_mtime_ns, info.st_ctime_ns


def read(path):
    regular(path)
    with os.fdopen(os.open(path, os.O_RDONLY | os.O_NOFOLLOW), "rb") as f:
        return f.read()


def clean(data):
    require(not SENSITIVE.search(data), "potential credential")
    return data.decode()


def stable_db(path):
    regular(path)
    # immutable=1 prevents SQLite creating lock/shared-memory files. Never
    # interpret a database with outstanding journal state in this mode.
    for suffix in ("-journal", "-wal", "-shm"):
        require(not os.path.lexists(str(path) + suffix), "database journal present")


def inputs(mac, publisher):
    db, gov = mac / "portfolio", mac / "pace-governor"
    for p in (mac, db, gov, db / "milestones", publisher):
        require(p.is_dir() and not p.is_symlink(), "unsafe input directory")
    paths = {name: gov / name for name in SIDECARS | recover.SOURCES}
    paths.update({p.name: p for p in gov.glob("ws-*.html")})
    paths.update({"milestones/" + p.name: p for p in (db / "milestones").glob("*.json")})
    paths.update(
        {
            "db": db / "portfolio.db",
            "journal": publisher / "ownership.db",
            "receipt": publisher / "receipt.json",
        }
    )
    for name in ("db", "journal"):
        if os.path.lexists(paths[name]):
            stable_db(paths[name])
    result = {k: (p, regular(p)) for k, p in paths.items() if os.path.lexists(p)}
    # Check existence only. Do not open or copy a machine credential.
    if os.path.lexists(publisher / "publisher"):
        result["binding_present"] = (None, None)
    return result


def writer(paths, version):
    receipt = json.loads(read(paths["receipt"][0])) if "receipt" in paths else {}
    result = dict(receipt_matches=receipt.get("version") == version, mode="unfenced", pending=None)
    if "journal" not in paths and ("binding_present" in paths or "epoch" in receipt):
        result.update(mode="missing journal", position_matches=False)
    if "journal" in paths:
        with closing(
            sqlite3.connect(paths["journal"][0].as_uri() + "?mode=ro&immutable=1", uri=True)
        ) as db:
            row = db.execute("""SELECT json_extract(document,'$.version'), json_extract(document,'$.epoch'),
                json_extract(document,'$.sequence'), json_type(document,'$.pending'),
                json_type(document,'$.intent') FROM binding WHERE id=1""").fetchone()
        require(row and row[3] in ("null", "object"), "invalid publisher journal")
        result.update(
            mode="bound",
            pending=row[3] == "object" or row[4] is not None,
            position_matches=(row[0], row[1], row[2])
            == (version, receipt.get("epoch"), receipt.get("sequence")),
        )
    return result


def check_files(extra):
    for name in sorted(REQUIRED):
        require(name in extra, "missing " + name)
    require(extra.keys() <= SIDECARS, "unknown sidecar")
    for name, data in extra.items():
        value = clean(data)
        if name in REQUIRED:
            require(value.strip(), "empty required input")
        if name.endswith(".json"):
            doc = json.loads(value)
            require(isinstance(doc, dict), "invalid sidecar")
            if name == "cost.json":
                require(isinstance(doc.get("estimates"), dict), "invalid cost")
            else:
                require(
                    all(isinstance(s, str) and s for s in doc.values()), "invalid marker configuration"
                )
        if name == "owner-answers.jsonl":
            for line in value.splitlines():
                answer = json.loads(line)
                require(
                    isinstance(answer, dict) and {"id", "answer", "ts"} <= answer.keys(),
                    "invalid answer",
                )


def decisions(data, actions):
    try:
        return action_log.unmatched(data, actions)
    except ValueError as exc:
        raise Stop("Invalid or incomplete decisions file") from exc


def assess(state, rows, files, extra, authority, review=None, ids=None):
    conflicts = []
    newer = []
    pinned = state["rows"]
    for table in sorted(set(rows) | set(pinned)):
        old, now = pinned.get(table), rows.get(table)
        if old == now:
            continue
        if table == "snapshots" and old and now and now[: len(old)] == old:
            tail = now[len(old) :]
            streams = {w["ws"]: w for w in state["view"]["workstreams"]}
            expected = set(streams)
            stable = all(
                r["ws"] in streams
                and all(r[k] == streams[r["ws"]][k] for k in ("priority", "total", "done", "eta_hours"))
                for r in tail
            )
            groups = Counter((r["ts"], r["ws"]) for r in tail)
            stamps = {ts for ts, _ in groups}
            if (
                stable
                and [r["ts"] for r in tail] == sorted(r["ts"] for r in tail)
                and min(stamps) > state["view"]["ts"]
                and groups == Counter((ts, ws) for ts in stamps for ws in expected)
            ):
                newer.append("snapshots")
                continue
        conflicts.append(table)
    expected = state["files"]
    for name in (
        "portfolio.json",
        "budget.json",
        "prd.json",
        "history.jsonl",
        "report.html",
        "portfolio.html",
        "changelog.html",
    ):
        if name not in files or name not in expected:
            conflicts.append("required input")
    for w in state["view"]["workstreams"]:
        page = "ws-" + w["ws"] + ".html"
        if not files.get(page) or not expected.get(page):
            conflicts.append("missing report")
    for name in set(files) | set(expected):
        if name.endswith(".html"):
            continue
        if files.get(name) == expected.get(name):
            continue
        if (
            name == "history.jsonl"
            and expected.get(name)
            and files.get(name, "").startswith(expected[name])
        ):
            samples = [json.loads(s)["t"] for s in files[name][len(expected[name]) :].splitlines()]
            if (
                samples
                and samples[0] > state["quota"]["t"]
                and all(a < b for a, b in zip(samples, samples[1:]))
            ):
                newer.append("quota")
                continue
        conflicts.append("source file")
    derived = sum(
        files.get(n) != expected.get(n) for n in set(files) | set(expected) if n.endswith(".html")
    )
    missing = decisions(extra["decisions.md"], rows["actions"])
    audit = None
    if review is not None:
        audit = history_review.verify(review, extra["decisions.md"], rows["actions"], ids)
        require(missing == audit["occurrences"], "incomplete review")
        missing = 0
    if missing:
        conflicts.append("unmatched decisions")
    if (
        authority["pending"]
        or not authority["receipt_matches"]
        or not authority.get("position_matches", True)
    ):
        conflicts.append("publisher state")
    return dict(
        comparison="conflict" if conflicts else "append-only" if newer else "matched",
        conflicts=dict(Counter(conflicts)),
        advances=sorted(newer),
        derived_changes=derived,
        unmatched_decisions=missing,
        historical_review=audit,
        writer=authority,
        handoff_ready=False,
        counts={k: len(v) for k, v in rows.items()},
        sidecars=len(extra),
        missing_optional=len(OPTIONAL - extra.keys()),
        producer_quiescence="unverified",
        external_dependencies="not inspected",
        sidecar_baseline="not supplied",
    )


def capture(mac, publisher, state, version, attempts=3, review=None):
    for attempt in range(attempts):
        before = inputs(mac, publisher)
        require("db" in before, "missing Portfolio database")
        try:
            extra = {k: read(p) for k, (p, _) in before.items() if k in SIDECARS}
            check_files(extra)
            files = {
                k: read(p).decode()
                for k, (p, _) in before.items()
                if k not in SIDECARS | {"db", "journal", "receipt", "binding_present"}
            }
            rows = recover.read_database(before["db"][0])
            ids = None
            if review is not None:
                with closing(sqlite3.connect(before["db"][0].as_uri()+"?mode=ro&immutable=1", uri=True)) as db:
                    ids = history_review.identities(db, rows["actions"])
            result = assess(state, rows, files, extra, writer(before, version), review, ids)
        except (OSError, ValueError, KeyError, sqlite3.Error):
            if before == inputs(mac, publisher):
                raise
        else:
            if before == inputs(mac, publisher):
                result["attempts"] = attempt + 1
                return result, extra, {k: before[k][1][3] for k in extra}
        time.sleep(0.1)
    raise Stop("capture changed repeatedly")


def screen(state):
    # Check free text individually too, before JSON escaping can obscure it.
    for text in (*state["files"].values(), *state.get("pages", {}).values()):
        clean(text.encode())
    clean(json.dumps({k: state[k] for k in ("view", "rows", "quota")}).encode())


def pinned(root):
    root = root.absolute()
    require(not root.is_symlink(), "unsafe recovery")
    marker = read(root / "manifest.json")
    manifest = json.loads(marker)
    require(
        manifest["status"] == "verified"
        and manifest["layout"] == "split"
        and re.fullmatch("[a-f0-9]{64}", manifest["version"]),
        "invalid recovery",
    )
    for p in root.rglob("*"):
        require(not p.is_symlink(), "linked recovery path")
    hashes = {
        str(p.relative_to(root)): digest(read(p))
        for p in root.rglob("*")
        if p.is_file() and p != root / "manifest.json"
    }
    require(hashes == manifest["sha256"], "recovery changed")
    state = recover.reopen(root)
    require(marker == read(root / "manifest.json"), "pin changed during read")
    screen(state)
    return state, manifest["version"], digest(marker)


def output(parent, forbidden, name):
    path = parent.resolve(strict=True)
    for p in (
        *forbidden,
        Path(__file__).resolve().parents[1],
        Path.home() / ".onco-modal",
        Path.home() / ".portfolio-cloud",
    ):
        require(not path.is_relative_to(p.resolve()), "unsafe destination")
    return Path(tempfile.mkdtemp(prefix=name + "-", dir=path))


def reconcile(mac, publisher, pin, baseline=None, review=None):
    state, version, identity = pinned(pin)
    result, extra, times = capture(mac, publisher, state, version, review=review)
    if baseline:
        previous, meta = bundle(baseline, version, identity)
        result["sidecar_baseline"] = "matched"
        if (
            previous != extra
            or times["portfolio-notes.html"] != meta["mtime_ns"]["portfolio-notes.html"]
        ):
            result["sidecar_baseline"] = "changed"
            result["comparison"] = "conflict"
            result["conflicts"]["sidecar drift"] = 1
    return result, extra, times, version, identity


def backup(parent, mac, publisher, pin, baseline=None, review=None):
    result, extra, times, version, identity = reconcile(mac, publisher, pin, baseline, review)
    if result["comparison"] == "conflict":
        return result, None
    dest = output(parent, [mac, publisher, pin], "sidecars")
    try:
        for name, data in extra.items():
            recover.store(dest / name, data.decode())
        manifest = dict(
            version=version,
            pin=identity,
            mtime_ns=times,
            sha256={k: digest(v) for k, v in extra.items()},
            missing_optional=sorted(OPTIONAL - extra.keys()),
            dependencies=DEPENDENCIES,
            report=result,
        )
        recover.store(dest / "manifest.json", json.dumps(manifest, indent=2))
        require(bundle(dest, version, identity)[0] == extra, "backup mismatch")
        return result, dest
    except BaseException:
        shutil.rmtree(dest)
        raise


def bundle(path, version, identity):
    require(not path.is_symlink(), "unsafe backup")
    meta = json.loads(read(path / "manifest.json"))
    hashes = meta["sha256"]
    require(
        meta["version"] == version
        and meta["pin"] == identity
        and REQUIRED <= hashes.keys() <= SIDECARS
        and hashes.keys() == meta["mtime_ns"].keys(),
        "wrong backup",
    )
    extra = {k: read(path / k) for k in hashes}
    check_files(extra)
    require(all(digest(v) == hashes[k] for k, v in extra.items()), "backup changed")
    return extra, meta


def rollback(parent, pin, archive):
    state, version, identity = pinned(pin)
    extra, meta = bundle(archive, version, identity)
    dest = output(parent, [pin, archive], "rollback")
    try:
        db, gov = dest / "portfolio", dest / "pace-governor"
        db.mkdir(mode=0o700)
        recover.write_database(db / "portfolio.db", state["rows"])
        require(recover.read_database(db / "portfolio.db") == state["rows"], "rollback SQL mismatch")
        for name, text in state["files"].items():
            path = (db if name.startswith("milestones/") else gov) / name
            recover.store(path, clean(text.encode()))
            require(read(path) == text.encode(), "rollback source mismatch")
        for name, data in extra.items():
            recover.store(gov / name, data.decode())
            stamp = meta["mtime_ns"][name]
            os.utime(gov / name, ns=(stamp, stamp))
            require(read(gov / name) == data, "rollback mismatch")
        recover.store(dest / "rollback.json", json.dumps(meta, indent=2))
        return dest
    except BaseException:
        shutil.rmtree(dest)
        raise


def live(mac, publisher, review=None):
    # Explicit opt-in GET-only adapter. Never follow redirects with the owner proof.
    class NoRedirect(urllib.request.HTTPRedirectHandler):
        def redirect_request(self, *args):
            return None

    opener = urllib.request.build_opener(urllib.request.ProxyHandler({}), NoRedirect())
    site = read(publisher / "site").decode()
    require(re.fullmatch(r"https://[a-z]+-[a-z]+-\d+\.convex\.site", site), "invalid site")
    owner = read(publisher / "owner").decode()
    token = digest(("read:" + owner).encode())

    def fetch(block):
        req = urllib.request.Request(
            site + "/snapshot" + ("?block=" + block if block else ""),
            headers={"Authorization": "Bearer " + token},
            method="GET",
        )
        with opener.open(req, timeout=25) as res:
            require(res.status == 200, "packet unavailable")
            return json.load(res)

    packet = restore.unpack(fetch, owner)
    screen(packet[0])
    with tempfile.TemporaryDirectory(prefix="private-preflight-") as tmp:
        parent = Path(tmp)
        pin = recover.materialize(parent, packet, "split")
        report, archive = backup(parent, mac, publisher, pin, review=review)
        if archive:
            rollback(parent, pin, archive)
        report["rollback_verified"] = bool(archive)
    require(not Path(tmp).exists(), "cleanup incomplete")
    return report


def propose(mac, parent):
    # This offline path never opens a publisher file or invokes recovery.
    dbpath = mac / "portfolio/portfolio.db"
    path = mac / "pace-governor/decisions.md"
    for directory in (mac, dbpath.parent, path.parent):
        require(directory.is_dir() and not directory.is_symlink(), "unsafe source directory")
    stable_db(dbpath)
    before = regular(dbpath), regular(path)
    data = read(path)
    with closing(sqlite3.connect(dbpath.as_uri()+"?mode=ro&immutable=1", uri=True)) as db:
        actions = action_log.rows(db)
        ids = history_review.identities(db, actions)
    proposal = history_review.propose(data, actions, ids)
    stable_db(dbpath)
    require(before == (regular(dbpath), regular(path)), "history changed during read")
    dest = output(parent, [mac], "portfolio-decision-review")
    target = dest / "proposal.json"
    recover.store(target, json.dumps(proposal, indent=2))
    require(json.loads(read(target)) == proposal, "proposal readback failed")
    return dict(directory=dest.name, proposal_sha256=digest(read(target)),
                candidates=dict(Counter(item["match"] for item in proposal["bindings"])),
                unmatched_decisions=action_log.unmatched(data, actions), approved=0,
                handoff_ready=False)


def main():
    os.umask(0o077)
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("mode", choices=["propose", "live-check", "check", "backup", "rollback"])
    for key in ("mac", "publisher", "pin", "parent", "archive"):
        parser.add_argument("--" + key, type=Path)
    parser.add_argument("--review-file", type=Path)
    parser.add_argument("--review-sha256")
    args = parser.parse_args()
    review = None
    if args.review_file is not None or args.review_sha256 is not None:
        require(args.mode in ("check", "backup", "live-check") and args.review_file and args.review_sha256,
                "supply both review options only for checks or backup")
        review = (args.review_file, args.review_sha256)
    mac = (args.mac or Path.home() / ".onco-modal").absolute()
    publisher = (args.publisher or Path.home() / ".portfolio-cloud").absolute()
    if args.mode == "propose":
        require(args.parent and not any([args.publisher, args.pin, args.archive]), "need --parent and optional --mac")
        report = propose(mac, args.parent)
    elif args.mode == "live-check":
        require(
            not any([args.mac, args.publisher, args.pin, args.parent, args.archive]),
            "live-check takes no options",
        )
        report = live(mac, publisher, review)
    elif args.mode == "rollback":
        require(args.pin and args.archive and args.parent, "required arguments")
        output_parent = args.parent.resolve(strict=True)
        require(
            not any(output_parent.is_relative_to(p.resolve()) for p in (mac, publisher)),
            "unsafe destination",
        )
        report = {"directory": rollback(args.parent, args.pin, args.archive).name}
    elif args.mode == "backup":
        require(args.pin and args.parent, "required arguments")
        report, dest = backup(args.parent, mac, publisher, args.pin, args.archive, review)
        if dest:
            report["directory"] = dest.name
    else:
        require(args.pin, "pin required")
        report = reconcile(mac, publisher, args.pin, args.archive, review)[0]
    print(json.dumps(report, sort_keys=True))
    return 2 if report.get("comparison") == "conflict" else 0


if __name__ == "__main__":
    try:
        raise SystemExit(main())
    except Stop as exc:
        raise SystemExit("Preflight stopped: " + str(exc)) from None
    except Exception as exc:
        raise SystemExit("Preflight stopped: " + type(exc).__name__) from None
