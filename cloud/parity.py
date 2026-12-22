"""Capture the desktop generation for parity.mjs. Private data stays in a pipe."""
import base64
import contextlib
import gzip
import hmac
import io
import json
import os
import stat
import sys
import time
import urllib.request

from sync import HOME, capture, sha, AESGCM


def fixture(candidate):
    owner = (HOME / "owner").read_text()
    key = AESGCM(bytes.fromhex(sha("data:" + owner)))
    url = (HOME / "site").read_text() + "/snapshot"
    deadline = time.monotonic() + 95
    last = None
    while time.monotonic() < deadline:
        if not candidate:
            version = json.loads((HOME / "receipt.json").read_text())["version"]
            if version == last:
                time.sleep(1)
                continue
        desktop = {}
        try:
            with contextlib.redirect_stdout(io.StringIO()):
                state = capture(None, desktop)
        except (RuntimeError, ValueError, OSError):
            time.sleep(1)
            continue
        if candidate:
            raw = json.dumps(state).encode()
            version = hmac.new(owner.encode(), raw, "sha256").hexdigest()
            nonce = os.urandom(12)
            data = nonce + key.encrypt(nonce, gzip.compress(raw), version.encode())
            packet = dict(version=version, data=base64.b64encode(data).decode())
        else:
            req = urllib.request.Request(url, headers={"Authorization":"Bearer " + sha("read:" + owner)})
            with urllib.request.urlopen(req, timeout=10) as response:
                packet = json.load(response)
            if packet["version"] != version:
                time.sleep(1)
                continue
            blob = base64.b64decode(packet["data"])
            raw = gzip.decompress(key.decrypt(blob[:12], blob[12:], version.encode()))
            if hmac.new(owner.encode(), raw, "sha256").hexdigest() != version:
                raise ValueError("Digest mismatch")
            remote = json.loads(raw)
            if state["view"]["ts"] != remote["view"]["ts"]:
                last = version
                continue
            for field in ("view","pages","quota"):
                if state[field] != remote[field]:
                    raise ValueError("Generation mismatch")
            if state["files"]["changelog.html"] != remote["files"]["changelog.html"]:
                raise ValueError("Changelog mismatch")
        return dict(desktop=desktop, packet=packet, view=state["view"], quota=state["quota"],
                    actionCount=len(state["rows"]["actions"]))
    raise RuntimeError("Unable to align desktop and verified generation")


if __name__ == "__main__":
    if not stat.S_ISFIFO(os.fstat(1).st_mode) and not stat.S_ISSOCK(os.fstat(1).st_mode):
        sys.exit("Use node parity.mjs")
    json.dump(fixture("--candidate" in sys.argv), sys.stdout)
