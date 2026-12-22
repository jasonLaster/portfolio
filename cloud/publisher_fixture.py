"""Synthetic child of rehearsal.mjs. No filesystem inputs beyond its disposable home."""
from contextlib import redirect_stdout
import io
import json
from pathlib import Path
import sys
from unittest.mock import patch
from urllib.parse import urlsplit

import sync
from test_recovery import fixture


def transport(req, **kwargs):
    url = urlsplit(req.full_url)
    if url.hostname != "fixture.invalid":
        raise RuntimeError("Unexpected transport target")
    print(json.dumps(dict(path=url.path + ("?" + url.query if url.query else ""),
                          headers=dict(req.header_items()), method=req.get_method(),
                          body=req.data.decode() if req.data else None)), flush=True, file=sys.__stdout__)
    response = json.loads(sys.stdin.readline())
    if response["status"] not in (200, 204):
        raise SystemExit(response["status"] - 300)
    stream = io.BytesIO(response["body"].encode())
    stream.status = response["status"]
    return stream


def capture(_):
    state = fixture()
    state["files"]["prd.json"] = json.dumps({"revision": sys.argv[1]})
    if sys.argv[1] == "older":
        state["view"]["ts"] -= 1
    return state


if __name__ == "__main__":
    # Parent creates a synthetic home with this marker. Never use default paths.
    if not (Path.home() / "disposable-fixture").is_file():
        sys.exit("Run with npm run test:writers")
    sync.ROOT = Path.home()
    with redirect_stdout(io.StringIO()), patch.object(sync, "capture", capture), patch.object(sync.urllib.request, "urlopen", transport):
        try:
            sync.sync(adopt=sys.argv[2:] or None)
        except RuntimeError as exc:
            if str(exc) in ("Snapshot timestamp regressed", "Captured generation has a stale parent",
                            "Publisher position diverged. Reconcile before continuing."):
                sys.exit(42)
            raise
