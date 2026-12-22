"""Independent processes sharing only a disposable Portfolio directory."""
import os
from pathlib import Path
import subprocess
import sys
import tempfile
import time
import unittest

HERE = Path(__file__).resolve().parent
LOG = ["log.py", "--kind", "policy", "--ws", "all", "--summary", "Synthetic", "--by", "owner"]


class MaintenanceTest(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.home = Path(tmp.name)
        self.root = self.home / "data"
        self.options = dict(cwd=HERE, text=True, env=dict(
            HOME=str(self.home), PATH=os.environ["PATH"], PORTFOLIO_HOME=str(self.root),
            PORTFOLIO_LIVE="0", PYTHONDONTWRITEBYTECODE="1"))
        self.settings = self.home / "settings.json"
        self.settings.write_text('{"workstreams":[{"id":"demo","name":"Demo","priority":1}]}')
        self.call("storage.py", self.settings)

    def call(self, *args, error=None):
        result = subprocess.run([sys.executable, "-B", *args], capture_output=True,
                                timeout=12, **self.options)
        if error:
            self.assertNotEqual(result.returncode, 0)
            self.assertIn(error, result.stderr)
        else:
            self.assertEqual(result.returncode, 0, result.stderr)
        return result.stdout.strip()

    def start(self, *args):
        job = subprocess.Popen([sys.executable, "-B", *args], stdin=subprocess.PIPE,
                               stdout=subprocess.PIPE, **self.options)
        def cleanup():
            if job.poll() is None:
                job.kill()
            job.communicate(timeout=5)
        self.addCleanup(cleanup)
        return job

    def wait_for(self, name):
        deadline = time.monotonic() + 6
        while not (self.root / name).exists():
            self.assertLess(time.monotonic(), deadline, name)
            time.sleep(.02)

    def test_controller_crash_and_nested_refresh(self):
        job = self.start("-c", """
import maintenance, server, sys
with maintenance.producer(server.ROOT):
    (server.ROOT / "ready").touch()
    sys.stdin.readline()
    assert server.regen()
""")
        self.wait_for("ready")
        controller = self.start("maintenance.py", "pause")
        self.wait_for(".portfolio-paused")
        self.call(*LOG, error="maintenance")
        self.call("maintenance.py", "resume", error="maintenance")
        controller.kill()
        controller.wait(timeout=3)
        self.assertEqual(self.call("maintenance.py", "status"), "draining")
        self.call("maintenance.py", "pause", "--timeout", "0", error="Still draining")
        self.call("maintenance.py", "resume", error="Still draining")
        job.communicate("\n", timeout=10)
        self.assertEqual(job.returncode, 0)
        self.assertTrue((self.root / "history.jsonl").stat().st_size)
        self.assertTrue((self.root / "portfolio.html").stat().st_size)
        self.assertEqual(self.call("maintenance.py", "status"), "paused")
        self.call(*LOG, error="maintenance")
        self.assertEqual(self.call("maintenance.py", "resume"), "active")
        self.call(*LOG)
        self.assertIn("Synthetic", (self.root / "decisions.md").read_text())

    def test_pause_waits_for_real_log(self):
        # Hold append open after SQLite commit until we admit a FIFO reader.
        import sqlite3
        from contextlib import closing
        fifo = self.root / "decisions.md"
        os.mkfifo(fifo)
        job = self.start(*LOG)
        with closing(sqlite3.connect(self.root / "portfolio.db")) as db:
            deadline = time.monotonic() + 5
            while not db.execute("select count(*) from actions").fetchone()[0]:
                self.assertLess(time.monotonic(), deadline)
                time.sleep(.02)
        controller = self.start("maintenance.py", "pause", "--timeout", "6")
        self.wait_for(".portfolio-paused")
        self.call("portfolio.py", error="maintenance")
        self.assertIsNone(controller.poll())
        reader = os.open(fifo, os.O_RDONLY | os.O_NONBLOCK)
        self.addCleanup(os.close, reader)
        self.assertEqual(job.wait(timeout=4), 0)
        self.assertIn(b"Synthetic", os.read(reader, 1024))
        self.assertEqual(controller.communicate(timeout=5)[0].strip(), "paused")
        self.assertEqual(controller.returncode, 0)

    def test_publisher_crash(self):
        job = self.start("-c", """
import sys
sys.path.insert(0, "../cloud")
import sync
def synthetic_transport(backup):
    (sync.ROOT / "publishing").touch()
    sys.stdin.readline()
sync.publish = synthetic_transport
sync.sync()
""")
        self.wait_for("publishing")
        controller = self.start("maintenance.py", "pause")
        self.wait_for(".portfolio-paused")
        self.assertEqual(self.call("maintenance.py", "status"), "draining")
        job.kill()
        job.wait(timeout=4)
        self.assertEqual(controller.communicate(timeout=4)[0].strip(), "paused")
        self.call("../cloud/sync.py", error="maintenance")
        self.assertEqual(self.call("maintenance.py", "status"), "paused")

    def test_reads_and_writers(self):
        self.call("-c", "import server; assert server.regen()")
        self.assertEqual(self.call("maintenance.py", "pause"), "paused")
        def stamp():
            return {f.name: (f.stat().st_mtime_ns, f.read_bytes())
                    for f in self.root.iterdir() if f.is_file()}
        (self.root / "webhook.url").write_text("https://fixture.invalid")
        before = stamp()
        self.call("-c", """
import os, runpy, time
os.environ["PORTFOLIO_LIVE"] = "1"
def stop(seconds):
    raise SystemExit(0)
time.sleep = stop
runpy.run_path("watcher.py")
""")
        for args in [LOG, ["storage.py", self.settings], ["portfolio.py"], ["report.py"],
                     ["pace.py"], ["../cloud/sync.py", "--backup"], ["../cloud/sync.py", "--adopt"]]:
            self.call(*args, error="maintenance")
        self.assertFalse((self.home / ".portfolio-cloud").exists())
        self.call("pace.py", "--no-log")
        self.call("-c", """
import json, server, threading, urllib.request
with server.S(("127.0.0.1", 0), server.H) as http:
    threading.Thread(target=http.serve_forever, daemon=True).start()
    def get(path):
        with urllib.request.urlopen(f"http://127.0.0.1:{http.server_port}" + path, timeout=3) as response:
            return response.read()
    assert b"Demo" in get("/")
    assert json.loads(get("/api/snapshot"))["workstreams"]
    for suffix in ("", "?refresh=1", "?refresh=1&pace=1"):
        assert json.loads(get("/api/changes" + suffix))["maintenance"]
    assert get("/refresh") == get("/")
    http.shutdown()
""")
        self.assertEqual(stamp(), before)
        self.call("maintenance.py", "resume")
        self.call("-c", "import server; assert server.regen()")
        self.assertNotEqual(stamp(), before)


if __name__ == "__main__":
    unittest.main()
