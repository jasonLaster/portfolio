"""Reassemble and verify a private Convex export without touching local sources."""
import base64
import gzip
import hmac
import json
import os
import sqlite3
import sys
import urllib.request
from pathlib import Path
from sync import HOME, sha, AESGCM


def download():
    owner = (HOME / "owner").read_text()
    key = AESGCM(bytes.fromhex(sha("data:" + owner)))
    url = (HOME / "site").read_text() + "/snapshot"

    def get(block=""):
        req = urllib.request.Request(url + ("?block=" + block if block else ""),
                                     headers={"Authorization": "Bearer " + sha("read:" + owner)})
        with urllib.request.urlopen(req, timeout=25) as response:
            packet = json.load(response)
        blob = base64.b64decode(packet["data"])
        version = block or packet["version"]
        raw = gzip.decompress(key.decrypt(blob[:12], blob[12:], version.encode()))
        if not hmac.compare_digest(hmac.new(owner.encode(), raw, "sha256").hexdigest(), version):
            raise ValueError("Export digest mismatch")
        return json.loads(raw)

    state = get()
    for name, blocks in state.pop("archive").items():
        items = [item for block in blocks for item in get(block)]
        if name == "history.jsonl":
            state["files"][name] = "".join(items) + state["files"][name]
        elif name == "snapshots":
            state["rows"][name] = items + state["rows"][name]
        else:
            raise ValueError("Unknown archive type")
    return state


def compare(state, backup):
    with sqlite3.connect((backup / "portfolio.db").as_uri() + "?mode=ro", uri=True) as db:
        db.row_factory = sqlite3.Row
        tables = {r[0] for r in db.execute("select name from sqlite_master where type='table' and name not like 'sqlite_%'")}
        if tables != set(state["rows"]):
            raise ValueError("Table mismatch")
        for table, rows in state["rows"].items():
            if rows != [dict(r) for r in db.execute(f'select * from "{table}" order by rowid')]:
                raise ValueError("Row mismatch")
    for path, text in state["files"].items():
        if (backup / path).read_bytes() != text.encode():
            raise ValueError("File mismatch")
    print("Full backup parity", {t:len(r) for t,r in state["rows"].items()}, len(state["files"]), "files")


if __name__ == "__main__":
    os.umask(0o077)
    state = download()
    if len(sys.argv) > 1:
        compare(state, Path(sys.argv[1]).resolve())
    else:
        with (HOME / "export.json").open("x") as f:
            json.dump(state, f)
