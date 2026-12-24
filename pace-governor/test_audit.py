"""Synthetic fixtures only. Run python3 pace-governor/test_audit.py."""
from collections import Counter
import json
from pathlib import Path
import sqlite3
import tempfile
import time
import unittest

import audit


class Audit(unittest.TestCase):
    def setUp(self):
        temp = tempfile.TemporaryDirectory()
        self.addCleanup(temp.cleanup)
        self.root = Path(temp.name)
        self.errors = []
        self.issue = lambda name, key: self.errors.append(name)
        self.streams = [dict(id="a", name="A & B", priority=1, paused=True,
                             groups=["Lab"], titles=["^Test"])]
        self.row = dict(ws="a", ts=100, running=0, open_threads=1, state="snooze",
                        priority=1, done=0, total=1)
        self.data = dict(ts=100, workstreams=[self.row], milestones=[])
        self.view = dict(ts=100, workstreams=[dict(self.row, label="A & B", policy="Paused",
                                                   batch_pending=True, group="Running")], milestones=[])

    def test_read_only(self):
        path = self.root/"missing.db"
        with self.assertRaises(sqlite3.OperationalError):
            audit.snapshot(path)
        self.assertFalse(path.exists())
        sqlite3.connect(path).close()
        with audit.read_db(path) as db, self.assertRaises(sqlite3.OperationalError):
            db.execute("create table forbidden(x)")

    def test_t3_precedence_and_filter(self):
        path = self.root/"test.db"
        db = sqlite3.connect(path)
        db.executescript("""
            create table orchestration_v2_projection_threads
                (thread_id,title,payload_json,archived_at,deleted_at);
            create table orchestration_v2_projection_runs(thread_id,status);
            insert into orchestration_v2_projection_threads values
              (1,'Test','{"group":{"name":"Lab"}}',null,null),
              (2,'Test','{}',1,null),(3,'Test','{"settledAt":"then"}',null,null);
            insert into orchestration_v2_projection_runs values
              (1,'waiting'),(2,'running'),(3,'completed');
        """)
        db.close()
        counts = audit.activity(path, [dict(id="b", titles=["Test"]), *self.streams], self.issue)
        self.assertEqual(counts, (Counter(a=1), Counter(a=1)))
        self.assertEqual(self.errors, ["unassigned active runs"])

    def test_export_and_hold(self):
        bundle = dict(rows=dict(snapshots=[self.row], milestones=[]), view=self.view)
        audit.compare(self.data, bundle, self.streams, self.issue, {"a"})
        self.assertEqual(self.errors, [])
        self.view["workstreams"][0].update(policy=None, label="Wrong", running=1)
        audit.compare(self.data, bundle, self.streams, self.issue, {"a"})
        self.assertCountEqual(self.errors, ["target policy", "target label", "target running"])

    def test_generation(self):
        self.view["ts"] += 1
        audit.compare(self.data, self.view, self.streams, self.issue)
        self.assertEqual(self.errors, ["different generations, retry"])

    def test_batch(self):
        (self.root/"batch-markers.json").write_text(json.dumps({"a": str(self.root)}))
        (self.root/"audit-batch.json").write_text('{"complete":true,"ids":["test"]}')
        self.assertEqual(audit.batches(self.root, time.time(), self.issue), {"a"})
        (self.root/"audit.json").write_text("{}")
        self.assertFalse(audit.batches(self.root, time.time(), self.issue))
        (self.root/"read-batch.json").write_text('{"id":"test"}')
        self.assertEqual(audit.batches(self.root, time.time(), self.issue), {"a"})
        self.assertFalse(audit.batches(self.root, time.time()+90000, self.issue))
        self.assertEqual(self.errors, ["batch outside tracking window"])

    def test_overview(self):
        html = "<tr><td>1</td><td>Batch pending · paused</td><td><a href='ws-a.html'>A &amp; B</a></td></tr>"
        audit.overview(html, self.view, self.issue)
        self.assertFalse(self.errors)
        audit.overview(html.replace("Batch pending · paused", "2 running"), self.view, self.issue)
        self.assertCountEqual(self.errors, ["display batch", "display running", "display policy"])

    def test_overview_v2(self):
        html = '<ul class="rows ws"><li><span class="n">1</span><svg class="g" aria-label="Working"></svg><a href="/ws-a.html">A &amp; B</a></li></ul>'
        audit.overview(html, self.view, self.issue)
        self.assertFalse(self.errors)
        audit.overview(html.replace('aria-label="Working"', 'aria-label="Paused"'), self.view, self.issue)
        self.assertEqual(self.errors, ["display state"])

    def test_distinguish_unmapped_from_absent(self):
        page = "<tr><td>G</td><td>Goal</td><td>No milestones yet</td></tr><tr><td>Goal</td></tr>"
        goals = [dict(id="G", text="Goal", ms=[])]
        audit.detail_goals(page, "a", goals, {}, self.issue)
        self.assertFalse(self.errors)
        audit.detail_goals(page, "a", goals, dict(milestones=[dict(id="m", status="done")]), self.issue)
        self.assertEqual(self.errors, ["display goal or progress"])

    def test_provider(self):
        audit.provider_policy("<tr><td><b>Codex</b></td></tr>", {"hold":["codex"]}, self.issue)
        self.assertEqual(self.errors, ["provider hold display"])

    def test_source_links_and_freshness(self):
        self.streams[0]["paused"] = False
        self.row["state"] = "idle"
        self.data["milestones"] = [dict(ws="a", id="old")]
        reports = dict(a=dict(workstream="a", updated="2020-01-01 1:00 PM PT",
                              milestones=[dict(id="new", status="in-progress")]))
        prd = dict(a=dict(goals=[dict(id="one", text="Goal", ms=["old"])]))
        audit.reconcile(self.data, self.streams, reports, prd, (Counter(), Counter(a=1)),
                        1577944800, self.issue)
        self.assertCountEqual(self.errors, ["stale report", "missing stored milestone",
                              "extra stored milestone", "broken goal link", "milestones without goal"])


if __name__ == "__main__":
    unittest.main()
