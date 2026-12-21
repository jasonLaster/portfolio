"""Exercise the standalone server with a disposable data directory."""
import json
import os
from pathlib import Path
import subprocess
import sys
import tempfile
import threading
import unittest
from urllib.request import urlopen


class PortfolioTest(unittest.TestCase):
    def test_local_server(self):
        with tempfile.TemporaryDirectory() as directory:
            env = dict(os.environ, PORTFOLIO_HOME=directory, PORTFOLIO_LIVE="0")
            subprocess.run([sys.executable, __file__, "--isolated"], check=True, env=env)


def exercise():
    import server
    from storage import ROOT, configure
    with server.S(("127.0.0.1", 0), server.H) as http:
        threading.Thread(target=http.serve_forever, daemon=True).start()
        def get(path):
            with urlopen(f"http://127.0.0.1:{http.server_port}{path}", timeout=10) as res:
                return res.read().decode()
        try:
            server.regen()
            assert "No workstreams configured" in get("/")
            assert json.loads(get("/api/snapshot"))["workstreams"] == []
            configure({"workstreams": [{"id":"sample","name":"Example & test","priority":1}]})
            (ROOT / "milestones").mkdir()
            (ROOT / "milestones/sample.json").write_text(json.dumps({
                "milestones": [{"name":"Demo","status":"done"}]
            }))
            page = get("/refresh")
            assert page.index("<h2>Workstreams") < page.index("<h2>Governor's read")
            snap = json.loads(get("/api/snapshot"))
            assert snap["workstreams"][0]["label"] == "Example & test"
            assert snap["milestones"][0]["name"] == "Demo"
            assert "Example &amp; test" in get("/ws-sample.html")
            assert "Pace report" in get("/report.html")
            assert "Changelog" in get("/changelog.html")
        finally:
            http.shutdown()


if __name__ == "__main__":
    if "--isolated" in sys.argv:
        exercise()
    else:
        unittest.main()
