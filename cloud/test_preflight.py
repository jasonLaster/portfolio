"""Synthetic, offline split-Mac preflight tests."""

import json
import sqlite3
import tempfile
import unittest
from contextlib import closing
from pathlib import Path
from unittest.mock import patch

import preflight as pf
import maintenance
import recover
from test_recovery import fixture


class SplitMac(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.root = Path(tmp.name)
        self.state = fixture()
        self.state["rows"]["snapshots"] = self.state["rows"]["snapshots"][-32:]
        self.state["files"]["history.jsonl"] = json.dumps(self.state["quota"]) + "\n"
        self.version = "a" * 64
        packet = (self.state, dict(version=self.version))
        self.pin = recover.materialize(self.root, packet, "split")
        self.mac = recover.materialize(self.root, packet, "split")
        self.pub = self.root / "publisher"
        self.pub.mkdir()
        (self.pub / "receipt.json").write_text(json.dumps(dict(version=self.version)))
        self.gov = self.mac / "pace-governor"
        self.extra = {
            "cost.json": '{"estimates":{}}',
            "decisions.md": "- 1:00 AM PT · [policy/demo0] Event 0 Why: Synthetic\n",
            "owner-answers.jsonl": '{"id":"q","answer":"yes","ts":1}\n',
            "portfolio-notes.html": "<p>Notes</p>",
            "batch-markers.json": '{"demo0":"/not-followed/*"}',
        }
        for name, text in self.extra.items():
            (self.gov / name).write_text(text)

    def backup(self, baseline=None):
        return pf.backup(self.root, self.mac, self.pub, self.pin, baseline)

    def test_paused_split_backup_rollback_and_owner_resume(self):
        root = self.mac / "portfolio"
        answers = self.gov / "owner-answers.jsonl"
        original = answers.read_bytes()

        class Owner:
            def send(self, status, *_):
                return status

            @maintenance.owner_post(root)
            def do_POST(self):
                answers.write_bytes(b"")
                return self.send(200)

        owner = Owner()
        self.assertEqual(maintenance.control(root, "pause"), "paused")
        self.assertEqual(owner.do_POST(), 503)
        self.assertTrue(owner.close_connection)
        self.assertEqual(answers.read_bytes(), original)
        report, archive = self.backup()
        self.assertEqual(report["comparison"], "matched")
        self.assertFalse(report["handoff_ready"])
        restored = pf.rollback(self.root, self.pin, archive)
        self.assertEqual(recover.read_database(restored / "portfolio/portfolio.db"), self.state["rows"])
        self.assertEqual((restored / "pace-governor/owner-answers.jsonl").read_bytes(), original)
        self.assertEqual(maintenance.control(root, "status"), "paused")
        self.assertEqual(maintenance.control(root, "resume"), "active")
        self.assertEqual(owner.do_POST(), 200)
        self.assertEqual(answers.read_bytes(), b"")

    def test_rollback_and_exclusions(self):
        for excluded in ["webhook.url", "trigger.json", "server.err", "compliance-seen.json"]:
            (self.gov / excluded).symlink_to(self.root / "missing")
        (self.pub / "owner").symlink_to(self.root / "missing")
        report, dest = self.backup()
        self.assertEqual(report["comparison"], "matched")
        self.assertFalse(report["handoff_ready"])
        self.assertEqual({p.name for p in dest.iterdir()}, set(self.extra) | {"manifest.json"})
        (self.gov / "portfolio-notes.html").write_text("New")
        self.assertEqual(self.backup(dest)[0]["comparison"], "conflict")
        restored = pf.rollback(self.root, self.pin, dest)
        self.assertEqual((self.gov / "portfolio-notes.html").read_text(), "New")
        self.assertEqual(recover.read_database(restored / "portfolio/portfolio.db"), self.state["rows"])
        for name, text in self.extra.items():
            self.assertEqual((restored / "pace-governor" / name).read_text(), text)
        for p in [dest, restored, *dest.rglob("*"), *restored.rglob("*")]:
            self.assertFalse(p.stat().st_mode & 0o077)
        (dest / "cost.json").write_text("{}")
        with self.assertRaises(pf.Stop):
            pf.rollback(self.root, self.pin, dest)

    def test_missing_secret_and_link(self):
        (self.gov / "owner-answers.jsonl").unlink()
        self.assertEqual(self.backup()[0]["missing_optional"], 1)
        path = self.gov / "decisions.md"
        path.unlink()
        with self.assertRaisesRegex(pf.Stop, "missing decisions"):
            self.backup()
        path.write_text("password=" + "x" * 15)
        with self.assertRaisesRegex(pf.Stop, "credential"):
            self.backup()
        path.unlink()
        path.symlink_to(self.gov / "cost.json")
        with self.assertRaisesRegex(pf.Stop, "unsafe file"):
            self.backup()

    def test_append_vs_rewrite(self):
        dbpath = self.mac / "portfolio/portfolio.db"
        with closing(sqlite3.connect(dbpath)) as db, db:
            db.execute("update snapshots set ts=ts+1 where ts=(select min(ts) from snapshots)")
        self.assertEqual(self.backup()[0]["comparison"], "conflict")
        with closing(sqlite3.connect(dbpath)) as db, db:
            db.execute("update snapshots set ts=ts-1 where rowid<=16")
            db.execute("""insert into snapshots select ts+1,ws,priority,state,running,open_threads,
                run_h24,run_h7,commits7,done,total,eta_hours from snapshots where rowid>16""")
        with (self.gov / "history.jsonl").open("a") as f:
            f.write(json.dumps(dict(self.state["quota"], t=self.state["quota"]["t"] + 1)) + "\n")
        report, archive = self.backup()
        self.assertEqual(report["advances"], ["quota", "snapshots"])
        self.assertEqual(report["comparison"], "append-only")
        with closing(sqlite3.connect(dbpath)) as db, db:
            db.execute("delete from milestones_history")
        self.assertIsNone(self.backup()[1])
        (self.pin / "pace-governor/budget.json").write_text("null")
        with self.assertRaisesRegex(pf.Stop, "recovery changed"):
            pf.rollback(self.root, self.pin, archive)

    def test_decisions_and_pending_journal(self):
        path = self.gov / "decisions.md"
        path.write_text("- 1:00 AM PT · Not imported\n")
        self.assertEqual(self.backup()[0]["unmatched_decisions"], 1)
        path.write_text(self.extra[path.name])
        with closing(sqlite3.connect(self.pub / "ownership.db")) as db, db:
            db.execute("create table binding(id integer primary key, document text)")
            db.execute(
                "insert into binding values (1,?)",
                (json.dumps(dict(pending={}, epoch=1, sequence=0, version=self.version)),),
            )
        report, dest = self.backup()
        self.assertTrue(report["writer"]["pending"])
        self.assertIsNone(dest)

        with closing(sqlite3.connect(self.pub / "ownership.db")) as db, db:
            db.execute("UPDATE binding SET document=?", (json.dumps(dict(
                pending=None, intent={"accepted": True}, epoch=1, sequence=1, version=self.version)),))
        report, dest = self.backup()
        self.assertTrue(report["writer"]["pending"])
        self.assertIsNone(dest)

    def test_receipt_and_snapshot_gaps(self):
        (self.pub / "publisher").touch()
        report, dest = self.backup()
        self.assertIsNone(dest)
        self.assertEqual(report["writer"]["mode"], "missing journal")
        (self.pub / "publisher").unlink()
        with closing(sqlite3.connect(self.mac / "portfolio/portfolio.db")) as db, db:
            db.execute("""insert into snapshots select ts+1,ws,priority,state,running,open_threads,
                run_h24,run_h7,commits7,done,total,eta_hours from snapshots where rowid=32""")
        self.assertIsNone(self.backup()[1])
        (self.mac / "portfolio/portfolio.db-wal").touch()
        with self.assertRaisesRegex(pf.Stop, "database journal present"):
            self.backup()

    def test_race_retries(self):
        path = self.gov / "portfolio-notes.html"
        original = pf.writer
        calls = []

        def mutate(*args):
            calls.append(1)
            path.write_text("Changed " + str(len(calls)))
            return original(*args)

        with patch.object(pf, "writer", side_effect=mutate):
            with self.assertRaisesRegex(pf.Stop, "capture changed"):
                self.backup()
        self.assertFalse(list(self.root.glob("sidecars-*")))

        def once(*args):
            return mutate(*args) if len(calls) == 3 else original(*args)

        with patch.object(pf, "writer", side_effect=once):
            result, dest = self.backup()
        self.assertEqual(result["attempts"], 2)
        self.assertEqual((dest / path.name).read_text(), "Changed 4")


if __name__ == "__main__":
    unittest.main()
