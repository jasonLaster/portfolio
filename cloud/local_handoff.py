"""Disk-backed, loopback-only Portfolio handoff rehearsal. No hosted configuration."""

import contextlib
import hashlib
import json
import os
import re
import secrets
import shutil
import signal
import socket
import sqlite3
import subprocess
import sys
import tempfile
import time
import urllib.error
import urllib.request
from pathlib import Path

HERE = Path(__file__).resolve().parent
LOOP = "http://127.0.0.1:"


def check(condition, label):
    if not condition:
        raise RuntimeError(label)


def sha(s):
    return hashlib.sha256(s.encode()).hexdigest()


def ports():
    with socket.socket() as a, socket.socket() as b:
        a.bind(("127.0.0.1", 0))
        b.bind(("127.0.0.1", 0))
        return a.getsockname()[1], b.getsockname()[1]


def run(args, cwd, env, *, data=None, expect=0):
    try:
        result = subprocess.run(
            args,
            cwd=cwd,
            env=env,
            input=data,
            capture_output=True,
            check=False,
            timeout=65,
        )
    except subprocess.TimeoutExpired:
        raise RuntimeError("Local rehearsal subprocess timed out") from None
    if result.returncode != expect:
        # Never echo CLI output, command arguments or generated keys.
        raise RuntimeError(
            f"{Path(args[0]).name} {args[1] if args[1] in ('deploy', 'env', 'run', 'keygen') else 'job'} returned {result.returncode}, expected {expect}"
        )
    return result.stdout.decode().strip()


class Local:
    def __init__(self, root, binary):
        self.root = root
        self.binary = binary
        self.port, self.http = ports()
        self.origin, self.site = LOOP + str(self.port), LOOP + str(self.http)
        self.env = {
            "PATH": os.environ["PATH"],
            "HOME": str(root),
            "TMPDIR": str(root),
            "CONVEX_PROVISION_HOST": self.origin,
            "CI": "1",
            "PYTHONDONTWRITEBYTECODE": "1",
            "NO_PROXY": "127.0.0.1,localhost",
            "DO_NOT_TRACK": "1",
        }
        self.instance = ["--instance-name", "portfolio-test", "--instance-secret", secrets.token_hex(32)]
        admin = run([binary, "keygen", "admin-key", *self.instance], root, self.env)
        self.cli_env = dict(
            self.env, CONVEX_SELF_HOSTED_URL=self.origin, CONVEX_SELF_HOSTED_ADMIN_KEY=admin
        )
        self.project = root / "project"
        (self.project / "convex").mkdir(parents=True)
        for name in ("http.js", "page.js", "schema.js", "store.js"):
            shutil.copyfile(HERE / "convex" / name, self.project / "convex" / name)
        shutil.copyfile(HERE / "package.json", self.project / "package.json")
        shutil.copytree(HERE / "node_modules", self.project / "node_modules", symlinks=True)
        self.owner = secrets.token_urlsafe(32)
        self.writer = secrets.token_hex(32)

    def cli(self, *args):
        return run([self.project / "node_modules/.bin/convex", *args], self.project, self.cli_env)

    def admin(self, name, **args):
        return json.loads(self.cli("run", "store:" + name, json.dumps(args)))

    def deploy(self):
        self.cli("deploy", "-y", "--typecheck", "disable")
        self.cli("env", "set", "READER_HASH", sha(sha("read:" + self.owner)))
        self.cli("env", "set", "WRITER_HASH", sha(self.writer))
        check(self.admin("status") == {"epoch": 0, "sequence": 0, "version": ""}, "fresh deployment")

    @contextlib.contextmanager
    def running(self):
        cmd = [
            self.binary,
            "--interface",
            "127.0.0.1",
            "--port",
            str(self.port),
            "--site-proxy-port",
            str(self.http),
            "--convex-origin",
            self.origin,
            "--convex-site",
            self.site,
            "--disable-beacon",
            "--control-plane-url",
            self.origin,
            *self.instance,
            "--local-storage",
            "objects",
            "state.sqlite3",
        ]
        process = subprocess.Popen(
            cmd, cwd=self.root, env=self.env, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL
        )
        try:
            for _ in range(200):
                check(process.poll() is None, "local backend exited during startup")
                try:
                    with urllib.request.urlopen(self.origin + "/version", timeout=1) as r:
                        if r.status == 200:
                            break
                except OSError:
                    time.sleep(0.1)
            else:
                raise RuntimeError("backend readiness timeout")
            yield
        finally:
            if process.poll() is None:
                process.terminate()
                try:
                    process.wait(timeout=10)
                except subprocess.TimeoutExpired:
                    process.kill()
                    process.wait()
            for port in (self.port, self.http):
                with socket.socket() as s:
                    check(s.connect_ex(("127.0.0.1", port)) != 0, "listener remained after shutdown")

    def machine(self, label, key=None):
        home = self.root / label
        cloud = home / ".portfolio-cloud"
        cloud.mkdir(parents=True)
        for name, value in {"owner": self.owner, "writer": self.writer, "site": self.site}.items():
            (cloud / name).write_text(value)
        if key:
            (cloud / "publisher").write_text(key)
        (home / "synthetic-only").touch()
        return home

    def child(self, home, mode, revision="", *, position=None, expect=0):
        args = [sys.executable, "-B", "-c", "from local_handoff import worker; worker()", mode, revision]
        if position:
            args.extend(
                [
                    str(position["epoch"]),
                    str(position["sequence"] if mode == "fresh-stale" else position["version"]),
                ]
            )
        return run(args, HERE, dict(self.env, HOME=str(home)), expect=expect)

    def transfer(self, position, key):
        result = self.admin("takeover", **position, publisherHash=sha(key))
        check(
            result == {"epoch": position["epoch"] + 1, "sequence": 0, "version": position["version"]},
            "takeover",
        )
        return result

    def read(self, version, entries=400):
        try:
            with urllib.request.urlopen(self.site + "/snapshot", timeout=5):
                raise RuntimeError("anonymous reader accepted")
        except urllib.error.HTTPError as exc:
            check(exc.code == 401, "unexpected anonymous status")
        run(
            ["node", HERE / "local_reader.mjs"],
            self.root,
            self.env,
            data=json.dumps({"site": self.site, "owner": self.owner, "version": version, "entries": entries}).encode(),
        )


def worker():
    """Run in a subprocess with its own synthetic home. Only replace local capture."""
    from unittest.mock import patch

    import recover
    import sync
    from test_recovery import fixture

    home = Path.home()
    sync.ROOT = home
    check((home / "synthetic-only").is_file(), "fixture marker")
    check(re.fullmatch(r"http://127\.0\.0\.1:\d+", (sync.HOME / "site").read_text()), "site guard")
    mode, revision = sys.argv[1:3]
    source = fixture()
    source["files"]["prd.json"] = json.dumps({"revision": revision})
    if mode in ("stale-html", "republish"):
        accepted = recover.download_packet()[0]
        source["rows"]["actions"] = accepted["rows"]["actions"]
        if mode == "republish":
            source["files"]["changelog.html"] = accepted["files"]["changelog.html"]
    if mode == "action-check":
        recovered = recover.download_packet()[0]
        check(len(recovered["rows"]["actions"]) == 401, "remote action count")
        check(recovered["rows"]["actions"][-1]["summary"] == "Direct <example>", "remote action")
        check("&lt;example&gt;" in recovered["files"]["changelog.html"], "escaped action")
        return
    if mode == "recover":
        packet = recover.download_packet()
        check(
            [len(packet[1]["archive"][name]) for name in ("snapshots", "history.jsonl")] == [8, 5],
            "archive counts",
        )
        root = recover.materialize(home, packet, "split")
        check(recover.reopen(root) == source, "restored state")
        return
    if mode == "fresh-stale":
        # Grant the retired host knowledge of the current parent AND position.
        # It still has its valid shared writer token, but only the retired machine key.
        def read(name):
            return (sync.HOME / name).read_text()

        url = read("site") + "/snapshot"
        request = urllib.request.Request(
            url, headers={"Authorization": "Bearer " + sha("read:" + read("owner"))}
        )
        with urllib.request.urlopen(request, timeout=10) as r:
            head = json.load(r)
        body = dict(head, previous=head["version"], operation=secrets.token_hex(32))
        headers = {
            "Authorization": "Bearer " + read("writer"),
            "X-Portfolio-Publisher": read("publisher"),
            "X-Portfolio-Epoch": sys.argv[3],
            "X-Portfolio-Sequence": sys.argv[4],
        }
        try:
            with urllib.request.urlopen(
                urllib.request.Request(url, json.dumps(body).encode(), headers), timeout=10
            ):
                raise RuntimeError("Retired publisher accepted")
        except urllib.error.HTTPError as exc:
            if exc.code == 409:
                sys.exit(49)
            raise
    original = urllib.request.urlopen

    def observe(req, **kwargs):
        is_head = req.get_method() == "POST" and req.full_url.endswith("/snapshot")
        if is_head and mode in ("crash", "retry"):
            identity = hashlib.sha256(req.data).hexdigest()
            if mode == "crash":
                (home / "sent").write_text(identity)
            else:
                check((home / "sent").read_text() == identity, "retry bytes changed")
                (home / "retried").touch()
        response = original(req, **kwargs)
        if mode == "crash" and is_head and response.status == 204:
            # Simulate death after acceptance but before the caller can record it.
            os._exit(73)
        return response

    try:
        with (
            patch.object(sync, "capture", return_value=source),
            patch.object(urllib.request, "urlopen", observe),
        ):
            sync.sync(adopt=sys.argv[3:] if mode == "adopt" else None)
    except RuntimeError as exc:
        if "Regenerate the changelog" in str(exc):
            sys.exit(53)
        if "rewrite accepted actions" in str(exc):
            sys.exit(51)
        if "pending direct action" in str(exc):
            sys.exit(52)
        raise
    except urllib.error.HTTPError as exc:
        if exc.code == 409:
            sys.exit(49)
        raise


def exercise(local):
    legacy = local.machine("legacy")
    key = secrets.token_hex(32)
    first = local.machine("first", key)
    with local.running():
        local.deploy()
        local.child(legacy, "publish", "legacy")
        start = local.admin("status")
        check(start["epoch"] == 0 and start["version"], "legacy write")
        pos = local.transfer(start, key)
        local.child(first, "adopt", position=pos)
        local.child(legacy, "publish", "blocked", expect=49)
        local.child(first, "crash", "committed", expect=73)
        accepted = local.admin("status")
        check(accepted["sequence"] == 1 and accepted["version"] != start["version"], "lost reply")
        print("Legacy, activation, rejection and crash after acceptance OK", flush=True)

    with contextlib.closing(
        sqlite3.connect((local.root / "state.sqlite3").as_uri() + "?mode=ro", uri=True)
    ) as db:
        check(db.execute("PRAGMA integrity_check").fetchall() == [("ok",)], "SQLite integrity")
    with local.running():
        check(local.admin("status") == accepted, "ownership after restart")
        local.child(first, "retry", "committed")
        check((first / "retried").exists() and local.admin("status") == accepted, "durable idempotency")
        local.child(first, "recover", "committed")
        local.read(accepted["version"])
        print("Restart, byte-identical retry, archive recovery and browser OK", flush=True)
        key2 = secrets.token_hex(32)
        second = local.machine("second", key2)
        pos = local.transfer(accepted, key2)
        local.child(second, "adopt", position=pos)
        local.child(second, "publish", "handoff")
        current = local.admin("status")
        check(current["sequence"] == 1 and current["version"] != accepted["version"], "second machine")
        local.child(first, "publish", "stale", expect=49)
        local.child(first, "fresh-stale", position=current, expect=49)
        check(local.admin("status") == current, "stale proposal changed head")
        key3 = secrets.token_hex(32)
        pos = local.transfer(current, key3)
        # Archive the old local proof and journal. Return to the first home
        # under a fresh epoch, starting from the accepted state.
        for name in ["publisher", "ownership.db"]:
            (first / ".portfolio-cloud" / name).rename(first / ("old-" + name))
        (first / ".portfolio-cloud/publisher").write_text(key3)
        local.child(first, "adopt", position=pos)
        local.child(first, "publish", "handoff")
        check(local.admin("status") == pos, "rollback changed accepted content")
        local.child(second, "publish", "retired", expect=49)
        local.child(first, "publish", "resumed")
        final = local.admin("status")
        check(
            final["epoch"] == 3 and final["sequence"] == 1 and final["version"] != pos["version"],
            "resumed",
        )
        local.child(first, "recover", "resumed")
        local.read(final["version"])
        print("Takeover, stale writer with fresh parent, rollback, resumed reader OK", flush=True)


    exercise_action(local, first, second, final)


def interrupted_log():
    import runpy
    import action_log

    phase, script = sys.argv[1:3]
    sys.argv = sys.argv[2:]
    sys.path.insert(0, str(Path(script).parent))
    original = urllib.request.urlopen
    markdown = action_log.project_markdown

    def observe(req, **kwargs):
        response = original(req, **kwargs)
        if phase == "accepted" and req.full_url.endswith("/snapshot") and response.status == 204:
            os._exit(74)
        return response

    def interrupt(*args):
        if phase == "markdown":
            markdown(*args)
        os._exit(75)

    urllib.request.urlopen = observe
    action_log.project_markdown = interrupt
    runpy.run_path(script, run_name="__main__")


def exercise_action(local, first, retired, parent):
    from test_recovery import fixture
    from recover import SCHEMA

    def database(home):
        return sqlite3.connect(home / "portfolio.db")

    for home in (first, retired):
        with contextlib.closing(database(home)) as db, db:
            db.execute("CREATE TABLE actions (" + SCHEMA["actions"] + ")")
            db.executemany("INSERT INTO actions VALUES (?,?,?,?,?,?,?)",
                           [tuple(row.values()) for row in fixture()["rows"]["actions"]])
        (home / "decisions.md").write_text("Existing\n")

    operation = secrets.token_hex(32)

    def log(home=first, phase=None, expect=0, summary="Direct <example>"):
        args = [sys.executable, "-B"]
        if phase:
            args.extend(["-c", "from local_handoff import interrupted_log; interrupted_log()", phase])
        args.extend([HERE.parent / "pace-governor/log.py", "--convex", operation, "--kind",
                     "policy", "--ws", "demo0", "--summary", summary, "--reason", "Synthetic"])
        return run(args, HERE, dict(local.env, HOME=str(home), PORTFOLIO_HOME=str(home)), expect=expect)

    def verify(home, count, appended):
        with contextlib.closing(database(home)) as db:
            check(db.execute("SELECT count(*) FROM actions").fetchone()[0] == count, "local count")
        lines = (home / "decisions.md").read_text().splitlines()
        check(lines[0] == "Existing" and len(lines) == 1 + appended, "markdown count")
        if appended:
            check(lines[-1].endswith("[policy/demo0] Direct <example> Why: Synthetic"), "markdown")

    def cancel(expect):
        run([sys.executable, "-B", HERE / "sync.py", "--cancel-unsent", operation],
            HERE, dict(local.env, HOME=str(first), PORTFOLIO_HOME=str(first)), expect=expect)

    log(expect=1)  # backend stopped
    cancel(0)
    operation = secrets.token_hex(32)
    log(expect=1)
    verify(first, 400, False)
    journal = first / ".portfolio-cloud/ownership.db"
    with contextlib.closing(sqlite3.connect(journal)) as db:
        saved = db.execute("SELECT document FROM binding").fetchone()[0]
        check(json.loads(saved)["intent"]["id"] == operation and "Direct <example>" not in saved,
              "encrypted offline intent")
    with local.running():
        local.child(first, "publish", "resumed", expect=52)
        log(phase="accepted", expect=74)
        accepted = local.admin("status")
        check(accepted["sequence"] == parent["sequence"] + 1, "action acceptance")
        verify(first, 400, False)
    with local.running():
        local.child(first, "action-check")
        local.read(accepted["version"], 401)
        cancel(1)
        log(phase="sql", expect=75)
        cancel(1)
        verify(first, 401, False)
        log(phase="markdown", expect=75)
        verify(first, 401, True)
        log()
        log()
        log(summary="Conflicting retry", expect=1)
        verify(first, 401, True)
        local.child(first, "publish", "resumed", expect=51)
        local.child(first, "stale-html", "later", expect=53)
        log(retired, expect=1)
        verify(retired, 400, False)
        check(local.admin("status") == accepted, "replay or stale publisher changed head")
        local.child(first, "republish", "later")
        check(local.admin("status")["sequence"] == accepted["sequence"] + 1, "resumed snapshot")
        local.child(first, "action-check")
        log()
        verify(first, 401, True)
        print("Offline action, remote restart, SQL and Markdown crashes, browser, stale writes and republish OK")


def main():
    os.umask(0o077)
    start = time.monotonic()
    urllib.request.install_opener(urllib.request.build_opener(urllib.request.ProxyHandler({})))
    binaries = sorted(
        (Path.home() / ".cache/convex/binaries").glob("precompiled-*/convex-local-backend")
    )
    check(binaries, "No cached Convex local backend")
    binary = binaries[-1]
    signal.signal(signal.SIGTERM, lambda *_: sys.exit(143))
    with tempfile.TemporaryDirectory(prefix="portfolio-local-") as tmp:
        exercise(Local(Path(tmp), binary))
    check(not Path(tmp).exists(), "temporary directory still present")
    print(binary.parent.name, "cleanup OK", round(time.monotonic() - start, 1), "seconds")


if __name__ == "__main__":
    main()
