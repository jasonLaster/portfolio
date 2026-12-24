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
            assert "No workstreams" in get("/") or "Overview" in get("/")
            assert json.loads(get("/api/snapshot"))["workstreams"] == []
            configure({"workstreams": [{"id":"sample","name":"Example & test","priority":1,"short":"Obsolete","emoji":"🔎"}]})
            (ROOT / "milestones").mkdir()
            (ROOT / "milestones/sample.json").write_text(json.dumps({
                "updated": "2026-07-01T02:00:00Z",
                "milestones": [{"name":"Demo","status":"done"}]
            }))
            page = get("/refresh")
            assert "class='mn v2'" in page
            assert "<h2>Needs you" in page and "<h2>Workstreams" in page
            assert page.index("<h2>Needs you") < page.index("<h2>Workstreams")
            assert server.overview_group({}, {"state":"run", "running":2}) == "Running"
            for key, label in (("paused","Paused"), ("closed","Closed"), ("pending","Queued"), ("snoozedUntil","Snoozed")):
                assert server.overview_group({key:True}, {"state":"snooze","running":0}) == label
                assert server.overview_group({key:True}, {"state":"snooze","running":1}) == "Running"
            assert "Obsolete" not in page
            snap = json.loads(get("/api/snapshot"))
            assert snap["workstreams"][0]["label"] == "Example & test"
            assert snap["milestones"][0]["name"] == "Demo"
            selected = get("/ws-sample.html")
            assert "Example &amp; test" in selected and "class='mn v2'" in selected
            assert "2026-06-30 7:00 PM PT" in get("/ws-sample.html?full=1")
            assert snap["milestones"][0]["updated"] == "2026-07-01T02:00:00Z"
            report = get("/report.html")
            assert "Quota &amp; pace" in report and "Auto · 5 min" in report
            assert "Pace report" in get("/report.html?full=1")
            assert "Schedule" in get("/schedule.html")
            assert "Design" in get("/design") and 'data-tok="--bg"' in get("/design")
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

            # The same open view observes a settings edit, a milestone edit,
            # and a snapshot-only change without a regeneration feedback loop.
            import sqlite3
            def changes():
                server.LAST_ATTEMPT = 0
                return json.loads(get("/api/changes?page=/ws-sample.html"))["version"]
            initial = changes()
            with sqlite3.connect(server.DB) as db:
                db.execute("update settings set document=replace(document, 'Example', 'Renamed')")
                db.commit()
                revised = changes()
                assert revised != initial and "Renamed" in get("/ws-sample.html")
                (ROOT / "milestones/sample.json").write_text(json.dumps({
                    "milestones": [{"name":"Next task","status":"in-progress"}]
                }))
                updated = changes()
                assert updated != revised and "Next task" in get("/ws-sample.html")
                def retired():
                    return db.execute("select ws,id,status from milestones_history order by rowid").fetchall()
                assert retired() == [("sample", "Demo", "done")]
                assert [m["id"] for m in json.loads(get("/api/snapshot"))["milestones"]] == ["Next task"]
                report = ROOT / "milestones/sample.json"
                original_report = report.read_text()
                for contents in ('{"milestones":[{"name":"Next task","status":"todo"}]}', '{'):
                    report.write_text(contents)
                    assert server.regen(full=False)
                    assert retired() == [("sample", "Demo", "done")]
                    assert db.execute("select id,status from milestones").fetchall() == [("Next task", "todo")]
                report.write_text('{"milestones":[]}')
                for _ in range(2):
                    assert server.regen(full=False)
                    assert json.loads(get("/api/snapshot"))["milestones"] == []
                    assert retired() == [("sample", "Demo", "done"), ("sample", "Next task", "todo")]
                report.write_text(original_report)
                updated = changes()
                db.execute("update snapshots set running=2, state='run'")
                db.commit()
                with patch.object(server.subprocess, "run") as run:
                    assert changes() != updated
                    assert 'aria-label="Working"' in get("/")
                    run.assert_not_called()

            configure({"workstreams":[{"id":"demo3","name":"Demo 3","paused":True,"priority":1}]})
            assert server.regen(full=False)
            with sqlite3.connect(server.DB) as db:
                db.execute("update snapshots set ws='demo3', state='snooze', running=1")
            assert 'aria-label="Working"' in get("/")
            assert '● 1 running · paused' in get("/ws-demo3.html?full=1")
            with sqlite3.connect(server.DB) as db:
                db.execute("update snapshots set running=0")
            (ROOT / "batch-markers.json").write_text(json.dumps({"demo3": str(ROOT)}))
            marker = ROOT / "read-batch.json"
            before = server.page_version("/")
            marker.write_text('{"id":"test"}')
            assert before != server.page_version("/")
            row = json.loads(get("/api/snapshot"))["workstreams"][0]
            assert row["group"] == "Running" and row["running"] == 0 and row["batch_pending"]
            assert 'aria-label="Working"' in get("/")
            assert "● Batch pending · paused" in get("/ws-demo3.html?full=1")
            marker.rename(ROOT / "read-batch-archived.json")
            assert not server.pending_batches()
            marker = ROOT / "audit-batch.json"
            marker.write_text('{"ids":["test"],"complete":true}')
            assert server.pending_batches() == {"demo3"}
            os.utime(marker, (100,100))
            assert not server.pending_batches()
            marker.touch()
            (ROOT / "audit.json").write_text("{}")
            assert not server.pending_batches()
            assert json.loads(get("/api/snapshot"))["workstreams"][0]["group"] == "Paused"
            configure({"workstreams":[{"id":"sample","name":"Renamed","priority":1}]})
            assert server.regen(full=False)

            unmapped = "<body>1 of 2 milestones done. No milestones yet. Manager to define milestones.</body>"
            assert "No milestones linked" in server.wrap(unmapped, "/ws-demo3.html", full=True)
            assert "No milestones yet" in server.wrap("<body>No milestones yet</body>", "/ws-demo3.html", full=True)

            # The note's age follows its source, even after an overnight rebuild.
            notes = ROOT / "portfolio-notes.html"
            notes.write_text("<h2>Portfolio manager's read (updated 10:10 AM PT)</h2>"
                             "<div class='card'><b>Test.</b> New source.</div>")
            os.utime(notes, (1700000000, 1700000000))
            server.LAST_ATTEMPT = 0
            with patch.object(server.time, "sleep", side_effect=StopIteration) as sleep:
                try:
                    server.report_loop()
                except StopIteration:
                    pass
                sleep.assert_called_once_with(15)
            refreshed = server.reshape_overview((ROOT / "portfolio.html").read_text())
            assert "Portfolio manager's read" in refreshed and "New source." in refreshed
            assert "data-ts='1700000000' data-pre='notes updated '" in refreshed
            assert 'id="streams-idle"' in refreshed
            assert 'id="streams-idle"' in server.reshape_overview(
                (ROOT / "portfolio.html").read_text().replace(notes.read_text(), ""))

            # Hold the first build while a second request joins it.
            from concurrent.futures import ThreadPoolExecutor
            entered, release = threading.Event(), threading.Event()
            def build(*args, **kwargs):
                entered.set()
                assert release.wait(5)
                os.utime(ROOT / "portfolio.html", (100,100))
            joined = threading.Event()
            lock = server.CHECK
            class ObservedLock:
                def acquire(self, blocking):
                    if blocking and lock.locked(): joined.set()
                    return lock.acquire(blocking=blocking)
                def release(self):
                    lock.release()
            with patch.object(server, "CHECK", ObservedLock()), patch.object(server.subprocess, "run", side_effect=build) as run:
                with ThreadPoolExecutor(2) as pool:
                    first = pool.submit(get, "/refresh?page=/ws-sample.html")
                    assert entered.wait(5)
                    second = pool.submit(get, "/refresh?page=/ws-sample.html")
                    assert joined.wait(5)
                    assert json.loads(get("/api/changes"))["busy"]
                    release.set()
                    for result in (first, second):
                        assert "Next task" in result.result(timeout=5)
                    run.assert_called_once()
            with patch.object(server.subprocess, "run", side_effect=OSError("test failure")):
                assert json.loads(get("/api/changes?refresh=1"))["failed"]
                assert "Next task" in get("/ws-sample.html")
        finally:
            http.shutdown()


if __name__ == "__main__":
    if "--isolated" in sys.argv:
        exercise()
    else:
        unittest.main()
