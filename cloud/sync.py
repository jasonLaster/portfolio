"""Encrypted single-publisher bridge. Run once per minute on the collector Mac."""
import base64, gzip, hashlib, hmac, json, os, re, secrets, sqlite3, sys, time
import urllib.error, urllib.request
from contextlib import closing
import gate
import action_log
import maintenance  # gate resolves the shared collector modules in both layouts
from pathlib import Path
from cryptography.hazmat.primitives.ciphers.aead import AESGCM

HOME = Path.home() / ".portfolio-cloud"
ROOT = Path(os.getenv("PORTFOLIO_HOME", "~/.portfolio")).expanduser()
GOV = Path(os.getenv("PORTFOLIO_REPORTS", ROOT)).expanduser()


def sha(value):
    return hashlib.sha256(value.encode()).hexdigest()


def _strip_div_blocks(text, open_pat):
    """Remove every <div ...>...</div> matching open_pat, balancing nested <div> tags."""
    out = []
    pos = 0
    tag_re = re.compile(r"<div\b|</div\s*>", re.I)
    for m in re.finditer(open_pat, text, re.S | re.I):
        if m.start() < pos:
            continue
        out.append(text[pos:m.start()])
        depth = 1
        end = m.end()
        for t in tag_re.finditer(text, m.end()):
            if t.group(0).lower().startswith("</"):
                depth -= 1
            else:
                depth += 1
            if depth == 0:
                end = t.end()
                break
        pos = end
    out.append(text[pos:])
    return "".join(out)


PUBLIC_RETRO_ALLOWLIST = {"translation"}


def public_pages(pages):
    """Sanitize rendered v2 pages for optional public read-only publication."""
    rules = []
    redact_file = HOME / "public-redact.json"
    if redact_file.exists():
        try:
            rules = json.loads(redact_file.read_text())
        except Exception:
            rules = []
    out = {}
    for name, body in pages.items():
        m_ws = re.fullmatch(r"ws-([a-z0-9_-]+)\.html", name)
        ws_id = m_ws.group(1) if m_ws else None
        keep_retro = ws_id in PUBLIC_RETRO_ALLOWLIST
        strip_panels = "brief|work" if keep_retro else "retrospective|brief|work"
        # Strip private tab panels, their tab buttons, and jump-to-Work links.
        clean = _strip_div_blocks(body, rf"""<div\b[^>]*data-panel=['"]?(?:{strip_panels})['"]?[^>]*>""")
        clean = re.sub(
            rf"""<button\b[^>]*data-tab=['"]?(?:{strip_panels})['"]?[^>]*>.*?</button>""",
            "",
            clean,
            flags=re.S | re.I,
        )
        clean = re.sub(
            r"""<button\b[^>]*data-jump-tab=['"]?work['"]?[^>]*>.*?</button>""",
            "",
            clean,
            flags=re.S | re.I,
        )
        if not keep_retro:
            # Overview was hidden behind the stripped Retrospective landing tab; unhide it.
            clean = re.sub(
                r"""(<div\b[^>]*data-panel=['"]?overview['"]?[^>]*)\s+hidden\b([^>]*>)""",
                r"\1\2",
                clean,
                flags=re.S | re.I,
            )
        # If fewer than 2 tabs remain (e.g. Overview only), drop the tab bar entirely.
        def _clean_tabbar(m):
            nav = m.group(0)
            tabs = re.findall(r"""\brole=['"]?tab(?=['"\s>])""", nav, re.I)
            return nav if len(tabs) >= 2 else ""
        clean = re.sub(r"""<nav\b[^>]*class=['"][^'"]*ws-tabs[^'"]*['"][^>]*>.*?</nav>""", _clean_tabbar, clean, flags=re.S | re.I)
        clean = re.sub(
            r"""<a\b[^>]*href=['"]?(?:t3code://|/refresh|[^'">\s]*\?full=1)[^>]*>.*?</a>""",
            "",
            clean,
            flags=re.S | re.I,
        )
        clean = re.sub(r"/Users/[^/\s\"'<>]+/", "~/", clean)
        for pat, rep in rules:
            clean = re.sub(pat, rep, clean)
        out[name] = clean
    return out


def init(url):
    if not re.fullmatch(r"https://[a-z]+-[a-z]+-\d+\.convex\.site", url):
        raise ValueError("Use the dedicated project site URL")
    HOME.mkdir(mode=0o700, exist_ok=False)
    owner, writer = secrets.token_urlsafe(32), secrets.token_hex(32)
    (HOME / "owner").write_text(owner)
    (HOME / "writer").write_text(writer)
    (HOME / "site").write_text(url)
    (HOME / "hashes").write_text(f"READER_HASH={sha(sha('read:' + owner))}\nWRITER_HASH={sha(writer)}\n")


def sources():
    for name in ("history.jsonl", "portfolio.json", "prd.json", "budget.json", "report.html",
                 "changelog.html", "portfolio.html", "schedule.html"):
        if (GOV / name).exists():
            yield GOV / name
    yield from sorted(GOV.glob("ws-*.html"))
    yield from sorted((ROOT / "milestones").glob("*.json"))


def stamp():
    return [(p, p.stat().st_mtime_ns, p.stat().st_size) for p in sources()]


def capture(backup, desktop=None):
    before = stamp()
    with sqlite3.connect((ROOT / "portfolio.db").as_uri() + "?mode=ro", uri=True) as db:
        db.row_factory = sqlite3.Row
        db.execute("begin")
        tables = {r[0] for r in db.execute("select name from sqlite_master where type='table'")}
        rows = {t: [dict(r) for r in db.execute(f"select * from {t} order by rowid")]
                for t in ("actions", "snapshots", "milestones", "milestones_history", "settings") if t in tables}
        if backup:
            with sqlite3.connect(backup / "portfolio.db") as copy:
                db.backup(copy)
                assert copy.execute("pragma integrity_check").fetchone()[0] == "ok"
        port = int(os.getenv("PORTFOLIO_PORT", "8765"))
        with urllib.request.urlopen(f"http://127.0.0.1:{port}/api/snapshot", timeout=10) as response:
            view = json.load(response)
        latest = max(r["ts"] for r in rows["snapshots"])
        current = [r for r in rows["snapshots"] if r["ts"] == latest]
        if not view["workstreams"] or latest != view["ts"] or view["milestones"] != rows["milestones"] or any(
            {k: w[k] for k in current[0]} not in current for w in view["workstreams"]
        ):
            raise RuntimeError("Desktop and SQLite diverged")
    files = {}
    for p, _, size in before:
        name = p.name if p.parent == GOV else "milestones/" + p.name
        raw = p.read_bytes()
        if not size or (p.suffix == ".html" and b"</html>" not in raw.lower()):
            raise RuntimeError("Incomplete source " + name)
        if p.suffix == ".json":
            json.loads(raw)
        if backup:
            (backup / name).parent.mkdir(exist_ok=True)
            (backup / name).write_bytes(raw)
        files[name] = raw.decode()
    if before != stamp():
        raise RuntimeError("Reports changed during capture")
    quota = json.loads(files["history.jsonl"].strip().splitlines()[-1])
    required = ["portfolio.html", "report.html", "changelog.html"]
    for w in view["workstreams"]:
        name = "ws-" + w["ws"] + ".html"
        required.append(name)
    if not all(name in files for name in required):
        raise RuntimeError("Missing report")
    # The desktop server applies current labels, policies, batch status and goal
    # corrections after generating the files. Preserve those separately for reading.
    if desktop is None:
        desktop = {}
    pages = {}
    if "schedule.html" in files:
        required.append("schedule.html")
    for name in required:
        if not re.fullmatch(r"[a-z0-9_-]+[.]html", name):
            raise ValueError("Invalid report path")
        with urllib.request.urlopen(f"http://127.0.0.1:{port}/{name}", timeout=10) as response:
            desktop[name] = response.read().decode()
        main = re.search(r"""<main\b[^>]*class=['"]?mn\b[^>]*>(.*?)</main>""", desktop[name], re.S)
        if not main:
            raise ValueError("Missing desktop content")
        pages[name] = re.sub(r"<script\b[^>]*>.*?</script>", "", main[1], flags=re.S | re.I)
    try:
        with urllib.request.urlopen(f"http://127.0.0.1:{port}/design", timeout=10) as response:
            design_html = response.read().decode()
        design_main = re.search(r"""<main\b[^>]*class=['"]?mn\b[^>]*>(.*?)</main>""", design_html, re.S)
        if design_main:
            pages["design.html"] = re.sub(r"<script\b[^>]*>.*?</script>", "", design_main[1], flags=re.S | re.I)
    except OSError:
        pass
    state = dict(rows=rows, files=files, view=view, quota=quota, pages=pages)
    gate.check(state, ROOT, GOV, desktop["portfolio.html"], HOME)
    if before != stamp():
        raise RuntimeError("Sources changed during audit")
    return state


def sync(backup=None, adopt=None, *, action=None):
    with maintenance.producer(ROOT):
        return _sync(backup, adopt, action)


def _sync(backup, adopt, action):
    publisher = HOME / "publisher"
    journal = HOME / "ownership.db"
    if not (publisher.exists() or journal.exists() or adopt):
        if action:
            raise RuntimeError("Action logging requires ownership")
        return publish(backup)
    # Hold this machine's lock across capture and acknowledgement. The Convex
    # transaction is the cross-machine boundary, even for copied local journals.
    import fcntl
    with (HOME / "publish.lock").open("a") as lock:
        fcntl.flock(lock, fcntl.LOCK_EX | fcntl.LOCK_NB)
        credential = publisher.read_text().strip()
        if not re.fullmatch("[a-f0-9]{64}", credential):
            raise ValueError("Invalid publisher credential")
        with closing(sqlite3.connect(journal)) as db:
            db.execute("PRAGMA synchronous=FULL")
            db.execute("CREATE TABLE IF NOT EXISTS binding(id INTEGER PRIMARY KEY, document TEXT NOT NULL)")
            return publish(backup, db, credential, adopt, action)


def publish(backup, db=None, credential=None, adopt=None, action=None):
    owner = (HOME / "owner").read_text()
    key = AESGCM(bytes.fromhex(sha("data:" + owner)))
    url = (HOME / "site").read_text() + "/snapshot"

    binding = None
    if db is not None:
        row = db.execute("SELECT document FROM binding WHERE id=1").fetchone()
        if adopt:
            if row:
                raise RuntimeError("Archive the reconciled local journal before a new binding")
            epoch, version = adopt
            binding = dict(epoch=int(epoch), sequence=0, version=version, site=url,
                           publisherHash=sha(credential), pending=None)
        elif row:
            binding = json.loads(row[0])
        else:
            raise RuntimeError("Explicit adoption required")
        if binding["site"] != url or binding["publisherHash"] != sha(credential):
            raise RuntimeError("Publisher binding mismatch")

    def save():
        with db:
            db.execute("INSERT OR REPLACE INTO binding VALUES (1,?)", (json.dumps(binding),))

    def request(body=None, block="", probe=False):
        write = body is not None
        token = (HOME / "writer").read_text() if write else sha("read:" + owner)
        headers = {"Authorization": "Bearer " + token}
        if binding and write:
            headers.update({"X-Portfolio-Publisher":credential, "X-Portfolio-Epoch":str(binding["epoch"]),
                            "X-Portfolio-Sequence":str(binding["sequence"])})
        query = "?probe" if probe else "?block=" + block if block else ""
        req = urllib.request.Request(url + query, json.dumps(body).encode() if write else None, headers)
        with urllib.request.urlopen(req, timeout=25) as response:
            return json.load(response) if response.status == 200 else None

    def check_position():
        if request({}, probe=True) != {k:binding[k] for k in ("epoch","sequence","version")}:
            raise RuntimeError("Publisher position diverged. Reconcile before continuing.")

    def authenticate(packet):
        version = packet["version"]
        blob = base64.b64decode(packet["data"], validate=True)
        raw = gzip.decompress(key.decrypt(blob[:12], blob[12:], version.encode()))
        if not hmac.compare_digest(hmac.new(owner.encode(), raw, "sha256").hexdigest(), version):
            raise RuntimeError("Invalid publisher packet")
        return json.loads(raw)

    def deliver():
        # Replay the *exact* ciphertext and identity after any ambiguous failure.
        # Never replace the saved parent with one obtained from a fresh read.
        operation = binding["pending"]
        if operation["previous"] != binding["version"]:
            raise RuntimeError("Journal parent mismatch")
        authenticate(operation)
        request(operation)
        seen = request()
        if not seen or any(seen[k] != operation[k] for k in ("version","data")):
            raise RuntimeError("Pending publication no longer current")
        binding.update(sequence=binding["sequence"]+1, version=seen["version"], pending=None)
        check_position()
        if binding.get("intent"):
            binding["intent"]["accepted"] = True
        save()
        return seen

    def encode(value):
        return json.dumps(value, separators=(",", ":"), allow_nan=False).encode()

    def digest(raw):
        return hmac.new(owner.encode(), raw, "sha256").hexdigest()

    def seal(raw, version):
        nonce = os.urandom(12)
        blob = nonce + key.encrypt(nonce, gzip.compress(raw, mtime=0), version.encode())
        return base64.b64encode(blob).decode()

    if action:
        operation_id, fields = action
        if not binding or adopt:
            raise RuntimeError("Adopt a publisher before writing actions")
        marker = ROOT / ".convex-actions"
        location = dict(root=str(ROOT.resolve()), gov=str(GOV.resolve()), home=str(HOME.resolve()))
        active = os.path.lexists(marker)
        if active and (marker.is_symlink() or json.loads(marker.read_text()) != location):
            raise RuntimeError("Action installation changed")
        if operation_id == "enable":
            if binding.get("intent") or binding["pending"]:
                raise RuntimeError("Finish pending work before activation")
            if "decisions" in binding:
                if fields is not None:
                    raise RuntimeError("Already active. Cannot replace historical review.")
                if not active:
                    raise RuntimeError("Missing activation marker")
                action_log.verify_prefix(action_log.markdown(GOV / "decisions.md"), binding["decisions"])
                return
            check_position()
            packet = request()
            if not packet or packet["version"] != binding["version"]:
                raise RuntimeError("Activation parent changed")
            position = action_log.baseline(ROOT, GOV, authenticate(packet)["rows"]["actions"], fields)
            if "review" in position:
                binding["historicalReview"] = position.pop("review")
            if not active:
                action_log.activate(marker, location)
            binding["decisions"] = position
            save()
            return
        if active != ("decisions" in binding):
            raise RuntimeError("Incomplete action activation")
        if active:
            data = action_log.markdown(GOV / "decisions.md")
            action_log.verify_prefix(data, binding["decisions"])
        source = None
        if operation_id in ("replay", "collect"):
            if binding.get("intent"):
                staged = binding["intent"]
                operation_id = staged["id"]
                fields = authenticate(staged)["row"]
                del fields["ts"]
            elif operation_id == "collect" and active:
                item = action_log.next_import(data, binding["decisions"], fields)
                if not item:
                    return False
                identity, fields, source = item
                operation_id = digest(identity.encode())
            else:
                return False
        if not re.fullmatch("[0-9a-f]{64}", operation_id):
            raise ValueError("Expected a 64-hex action ID")
        if fields is None:
            # No request can have escaped until pending was durably recorded.
            staged = binding.get("intent")
            if (not staged or staged["id"] != operation_id or staged["accepted"]
                    or binding["pending"]):
                raise RuntimeError("Only an unsent intent can be cancelled")
            del binding["intent"]
            save()
            return
        fingerprint = digest(encode(dict(sorted(fields.items()))))
        db.execute("CREATE TABLE IF NOT EXISTS completed_actions(id TEXT PRIMARY KEY, fingerprint TEXT)")
        prior = db.execute("SELECT fingerprint FROM completed_actions WHERE id=?", (operation_id,)).fetchone()
        if prior:
            if prior[0] != fingerprint:
                raise RuntimeError("Action ID reused with different fields")
            return
        if not binding.get("intent"):
            if binding["pending"]:
                raise RuntimeError("Resolve the pending snapshot first")
            prepared = action_log.prepare(ROOT, GOV, fields)
            if source:
                prepared["source"] = source["position"]
                prepared["row"]["ts"] = source["ts"]
            raw = encode(prepared)
            version = digest(raw)
            binding["intent"] = dict(id=operation_id, fingerprint=fingerprint,
                                     data=seal(raw, version), version=version, accepted=False)
            save()  # Durable before the first network access.
        intent = binding["intent"]
        if (intent["id"], intent["fingerprint"]) != (operation_id, fingerprint):
            raise RuntimeError("Retry the outstanding action with its original ID and fields")
        local = authenticate(intent)
        if (local["root"], local["gov"]) != (location["root"], location["gov"]):
            raise RuntimeError("Action projection destination changed")
        if "source" in local:
            action_log.verify_prefix(data, local["source"])
        if not intent["accepted"]:
            if not binding["pending"]:
                check_position()
                packet = request()
                if not packet or packet["version"] != binding["version"]:
                    raise RuntimeError("Action parent changed")
                current = action_log.prepare(ROOT, GOV, fields)
                if "length" in local:
                    action_log.verify_prefix(action_log.markdown(GOV / "decisions.md"),
                                             dict(size=local["length"], digest=local["markdown"]))
                elif local["markdown"] != current["markdown"]:
                    raise RuntimeError("Legacy projection input changed")
                if local["baseline"] != current["baseline"]:
                    raise RuntimeError("Projection inputs changed before submission")
                head = authenticate(packet)
                action_log.extend(head, local)
                raw = encode(head)
                version = digest(raw)
                binding["pending"] = dict(operation=operation_id, previous=binding["version"],
                                          version=version, data=seal(raw, version))
                save()
            deliver()
        action_log.project(ROOT, GOV, local)
        if "source" in local:
            binding["decisions"] = local["source"]
        del binding["intent"]
        db.execute("INSERT INTO completed_actions VALUES (?,?)", (operation_id, fingerprint))
        save()  # Same transaction as completion, after both projections.
        return operation_id

    if binding:
        if binding.get("intent"):
            raise RuntimeError("Resolve the pending direct action before snapshot publication")
        if binding["pending"]:
            deliver()
        check_position()
        if adopt:
            save()
            return

    # The collector may refresh between the SQLite read and the HTML audit.
    # Retry from scratch, never publish a mix of generations.
    for attempt in range(4):
        try:
            state = capture(backup)
            break
        except (RuntimeError, ValueError, OSError, sqlite3.Error):
            if backup or attempt == 3:
                raise
            time.sleep(2)
    old = request()
    previous = old["version"] if old else ""
    if binding and binding["version"] != previous:
        raise RuntimeError("Captured generation has a stale parent")
    if binding and old:
        parent = authenticate(old)
        if state["view"]["ts"] < parent["view"]["ts"]:
            raise RuntimeError("Snapshot timestamp regressed")
        action_log.guard(parent, state)
        if "decisions" in binding and state["rows"]["actions"] != parent["rows"]["actions"]:
            raise RuntimeError("Local actions bypassed the bound writer")

    def verify(packet, version, raw):
        blob = base64.b64decode(packet["data"])
        if gzip.decompress(key.decrypt(blob[:12], blob[12:], version.encode())) != raw:
            raise RuntimeError("Remote parity failed")
        return len(blob)

    counts = {t: len(a) for t, a in state["rows"].items()}
    # Freeze full blocks in source order. Keep the changing tail in the live document.
    # Only reuse a verified receipt from this deployment. --backup rechecks every block.
    cache = HOME / "receipt.json"
    prior = json.loads(cache.read_text()) if not backup and old and cache.exists() else {}
    known = set(prior.get("verifiedBlocks", [])) if prior.get("site") == url else set()
    state["archive"] = {}
    checked = []
    for name, items, size in [
        ("snapshots", state["rows"]["snapshots"], 2000),
        ("history.jsonl", state["files"]["history.jsonl"].splitlines(keepends=True), 500)
    ]:
        ids = state["archive"][name] = []
        end = len(items) // size * size
        for offset in range(0, end, size):
            raw = encode(items[offset:offset+size])
            block = digest(raw)
            if block not in known:
                request({"data": seal(raw, block)}, block)
                verify(request(block=block), block, raw)
            ids.append(block)
            checked.append(block)
        if name == "snapshots":
            state["rows"][name] = items[end:]
        else:
            state["files"][name] = "".join(items[end:])

    raw = encode(state)
    version = digest(raw)
    if version != previous:
        operation = dict(data=seal(raw, version), version=version, previous=previous)
        if binding:
            binding["pending"] = dict(operation, operation=secrets.token_hex(32))
            save()
            old = deliver()
        else:
            request(operation)
            old = request()
    elif binding:
        check_position()
    if old["version"] != version:
        raise RuntimeError("Concurrent publication")
    size = verify(old, version, raw)
    pub_version = prior.get("publicVersion", "")
    if (HOME / "public").exists() or os.getenv("PORTFOLIO_PUBLIC") == "1":
        pub_pages = public_pages(state["pages"])
        pub_base = json.dumps({"ts": state["view"]["ts"], "pages": pub_pages}, separators=(",", ":"), allow_nan=False)
        next_pub = sha(pub_base)
        if next_pub != pub_version:
            pub_payload = json.dumps(
                {"version": next_pub, "ts": state["view"]["ts"], "pages": pub_pages},
                separators=(",", ":"),
                allow_nan=False,
            )
            pub_req = urllib.request.Request(
                (HOME / "site").read_text() + "/public",
                json.dumps({"version": next_pub, "data": pub_payload}).encode(),
                {"Authorization": "Bearer " + (HOME / "writer").read_text(), "Content-Type": "application/json"},
            )
            try:
                with urllib.request.urlopen(pub_req, timeout=25) as resp:
                    if resp.status == 204:
                        pub_version = next_pub
            except urllib.error.HTTPError as err:
                if err.code != 404:
                    raise
    receipt = dict(version=version, verified=int(time.time()), bytes=size, site=url,
                   counts=counts, streams=len(state["view"]["workstreams"]), verifiedBlocks=checked)
    if pub_version:
        receipt["publicVersion"] = pub_version
    if binding:
        receipt.update(epoch=binding["epoch"],sequence=binding["sequence"])
    tmp = HOME / f"{os.getpid()}.tmp"
    tmp.write_text(json.dumps(receipt))
    tmp.replace(cache)
    if backup:
        (backup / "receipt.json").write_text(json.dumps(receipt))
    print(receipt["verified"], counts, size, "bytes,", len(checked), "blocks")


if __name__ == "__main__":
    os.umask(0o077)
    if sys.argv[1:2] != ["init"] or ROOT.exists():
        maintenance.command(ROOT)
    if sys.argv[1:2] == ["init"]:
        init(sys.argv[2])
    elif sys.argv[1:2] == ["--cancel-unsent"]:
        if len(sys.argv) != 3 or not re.fullmatch("[0-9a-f]{64}", sys.argv[2]):
            sys.exit("Usage: sync.py --cancel-unsent OPERATION_ID")
        sync(action=(sys.argv[2], None))
    elif sys.argv[1:2] == ["--adopt"]:
        if len(sys.argv) != 4:
            sys.exit("Usage: sync.py --adopt EPOCH HEAD_VERSION")
        sync(adopt=sys.argv[2:])
    else:
        backup = None
        if "--backup" in sys.argv:
            backup = HOME / f"backup-{int(time.time())}"
            backup.mkdir()
        sync(backup)
