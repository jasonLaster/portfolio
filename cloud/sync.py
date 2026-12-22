"""Encrypted single-publisher bridge. Run once per minute on the collector Mac."""
import base64, gzip, hashlib, hmac, json, os, re, secrets, sqlite3, sys, time
import urllib.request
import gate
from pathlib import Path
from cryptography.hazmat.primitives.ciphers.aead import AESGCM

HOME = Path.home() / ".portfolio-cloud"
ROOT = Path(os.getenv("PORTFOLIO_HOME", "~/.portfolio")).expanduser()
GOV = Path(os.getenv("PORTFOLIO_REPORTS", ROOT)).expanduser()


def sha(value):
    return hashlib.sha256(value.encode()).hexdigest()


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
        main = re.search(r"<main class=mn[^>]*>(.*?)</main>", desktop[name], re.S)
        if not main:
            raise ValueError("Missing desktop content")
        if name != "changelog.html":
            pages[name] = re.sub(r"<script\b[^>]*>.*?</script>", "", main[1], flags=re.S | re.I)
    state = dict(rows=rows, files=files, view=view, quota=quota, pages=pages)
    gate.check(state, ROOT, GOV, desktop["portfolio.html"], HOME)
    if before != stamp():
        raise RuntimeError("Sources changed during audit")
    return state


def sync(backup=None):
    owner = (HOME / "owner").read_text()
    key = AESGCM(bytes.fromhex(sha("data:" + owner)))
    url = (HOME / "site").read_text() + "/snapshot"

    def request(body=None, block=""):
        token = (HOME / "writer").read_text() if body else sha("read:" + owner)
        req = urllib.request.Request(url + ("?block=" + block if block else ""), json.dumps(body).encode() if body else None,
                                     {"Authorization": "Bearer " + token})
        with urllib.request.urlopen(req, timeout=25) as response:
            return json.load(response) if response.status == 200 else None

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
    def encode(value):
        return json.dumps(value, separators=(",", ":"), allow_nan=False).encode()

    def digest(raw):
        return hmac.new(owner.encode(), raw, "sha256").hexdigest()

    def seal(raw, version):
        nonce = os.urandom(12)
        blob = nonce + key.encrypt(nonce, gzip.compress(raw, mtime=0), version.encode())
        return base64.b64encode(blob).decode()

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
    previous = old["version"] if old else ""
    if version != previous:
        request(dict(data=seal(raw, version), version=version, previous=previous))
        old = request()
    if old["version"] != version:
        raise RuntimeError("Concurrent publication")
    size = verify(old, version, raw)
    receipt = dict(version=version, verified=int(time.time()), bytes=size, site=url,
                   counts=counts, streams=len(state["view"]["workstreams"]), verifiedBlocks=checked)
    tmp = HOME / f"{os.getpid()}.tmp"
    tmp.write_text(json.dumps(receipt))
    tmp.replace(cache)
    if backup:
        (backup / "receipt.json").write_text(json.dumps(receipt))
    print(receipt["verified"], counts, size, "bytes,", len(checked), "blocks")


if __name__ == "__main__":
    os.umask(0o077)
    if sys.argv[1:2] == ["init"]:
        init(sys.argv[2])
    else:
        backup = None
        if "--backup" in sys.argv:
            backup = HOME / f"backup-{int(time.time())}"
            backup.mkdir()
        sync(backup)
