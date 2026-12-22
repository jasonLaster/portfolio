"""Reassemble and verify a private Convex export without touching local sources."""
import base64
import gzip
import hmac
import json
import os
import re
import sqlite3
import sys
import urllib.request
from pathlib import Path
from sync import HOME, sha, AESGCM


BLOCKS = {"snapshots": 2000, "history.jsonl": 500}


def unpack(fetch, owner):
    """Authenticate a pinned head and each referenced block in manifest order."""
    key = AESGCM(bytes.fromhex(sha("data:" + owner)))

    def decode(packet, version):
        if not re.fullmatch("[0-9a-f]{64}", version):
            raise ValueError("Invalid version")
        blob = base64.b64decode(packet["data"], validate=True)
        raw = gzip.decompress(key.decrypt(blob[:12], blob[12:], version.encode()))
        if not hmac.compare_digest(hmac.new(owner.encode(), raw, "sha256").hexdigest(), version):
            raise ValueError("Export digest mismatch")
        return json.loads(raw)

    head = fetch("")
    version = head["version"]
    state = decode(head, version)
    archive = state.pop("archive")
    if set(archive) != set(BLOCKS):
        raise ValueError("Unexpected archive manifest")
    for name, blocks in archive.items():
        if not isinstance(blocks, list):
            raise ValueError("Invalid block list")
        items = []
        for block in blocks:
            if not isinstance(block, str) or not re.fullmatch("[0-9a-f]{64}", block):
                raise ValueError("Invalid block reference")
            packet = fetch(block)
            if not packet:
                raise ValueError("Missing archive block")
            part = decode(packet, block)
            if not isinstance(part, list) or len(part) != BLOCKS[name]:
                raise ValueError("Invalid archive block")
            items.extend(part)
        if name == "history.jsonl":
            state["files"][name] = "".join(items) + state["files"][name]
        else:
            state["rows"][name] = items + state["rows"][name]
    return state, {"version": version, "archive": archive}


def download_packet():
    owner = (HOME / "owner").read_text()
    url = (HOME / "site").read_text() + "/snapshot"

    def fetch(block):
        req = urllib.request.Request(url + ("?block=" + block if block else ""),
                                     headers={"Authorization": "Bearer " + sha("read:" + owner)})
        with urllib.request.urlopen(req, timeout=25) as response:
            if response.status != 200:
                raise ValueError("Missing head or archive block")
            return json.load(response)

    return unpack(fetch, owner)


def download():
    return download_packet()[0]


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
