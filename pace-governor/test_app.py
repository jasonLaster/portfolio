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
            configure({"workstreams": [{"id":"sample","name":"Example & test","priority":1,"emoji":"🔎"}]})
            (ROOT / "milestones").mkdir()
            (ROOT / "milestones/sample.json").write_text(json.dumps({
                "milestones": [{"name":"Demo","status":"done"}]
            }))
            page = get("/refresh")
            assert page.index("<h2>Workstreams") < page.index("<h2>Governor's read")
            assert 'id="streams-idle" hidden' in page
            assert 'aria-expanded="false" aria-controls="streams-idle"' in page
            assert 'id="streams-closed"' not in page
            assert server.overview_group({}, {"state":"run", "running":2}) == "Running"
            for key, label in (("paused","Paused"), ("closed","Closed"), ("pending","Queued"), ("snoozedUntil","Snoozed")):
                assert server.overview_group({key:True}, {"state":"snooze","running":0}) == label
            snap = json.loads(get("/api/snapshot"))
            assert snap["workstreams"][0]["label"] == "Example & test"
            assert snap["milestones"][0]["name"] == "Demo"
            assert '<details class="ws-group">' in page
            assert "🔎" in page
            selected = get("/ws-sample.html")
            assert "Example &amp; test" in selected
            assert '<details class="ws-group" open>' in selected
            report = get("/report.html")
            assert "Pace report" in report and "Early depletion risk" in report
            assert "Auto · 5 min" in report
            stamp = json.loads(get("/api/pace-time"))["updated"]
            from unittest.mock import patch
            with patch.object(server.subprocess, "run") as run:
                with patch.object(server.time, "time", return_value=stamp + 299):
                    server.refresh_pace()
                    run.assert_not_called()
                with patch.object(server.time, "time", return_value=stamp + 300):
                    server.refresh_pace()
                    run.assert_called_once()
                    assert "report.py" in run.call_args.args[0]
            assert "Changelog" in get("/changelog.html")
        finally:
            http.shutdown()


if __name__ == "__main__":
    if "--isolated" in sys.argv:
        exercise()
    else:
        unittest.main()
