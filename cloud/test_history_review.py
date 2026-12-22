"""Synthetic mapping checks. No live installation or credential inputs."""
from contextlib import closing
from copy import deepcopy
import json
import sqlite3
import unittest

import action_log
import history_review as review
import preflight
import test_preflight


class Review(unittest.TestCase):
    def setUp(self):
        fixture = test_preflight.SplitMac()
        fixture.setUp()
        self.addCleanup(fixture.doCleanups)
        self.fixture = fixture
        self.data = (fixture.extra["decisions.md"] + "- 1:05 PM PT · Event 1\n"
                     "- 1:06 PM PT · Event 2\n").encode()
        (fixture.gov / "decisions.md").write_bytes(self.data)
        self.actions = fixture.state["rows"]["actions"]
        self.root = fixture.mac / "portfolio"
        self.ids = list(range(1, len(self.actions)+1))
        report = preflight.propose(fixture.mac, fixture.root)
        self.assertEqual(report["candidates"], {"exact": 2})
        self.assertEqual(report["unmatched_decisions"], 2)
        self.path = fixture.root / report["directory"] / "proposal.json"
        self.assertEqual(self.path.stat().st_mode & 0o777, 0o600)
        self.assertNotIn("Event", self.path.read_text())
        self.proposal = json.loads(self.path.read_text())
        self.synthetic = deepcopy(self.proposal)
        self.synthetic.update(reviewer="synthetic fixture", reviewed_at="2026-01-01T00:00:00Z")
        for item in self.synthetic["bindings"]:
            item["reviewed"] = True

    def ref(self, doc):
        path = self.fixture.root / "synthetic.json"
        path.write_text(json.dumps(doc))
        path.chmod(0o600)
        return path, action_log.digest(path.read_bytes())

    def baseline(self, ref=None):
        return action_log.baseline(self.root, self.fixture.gov, self.actions, ref)

    def test_opt_in_only_and_audit(self):
        f = self.fixture
        self.assertIsNone(f.backup()[1])
        with self.assertRaises(RuntimeError):
            self.baseline()
        with self.assertRaises(ValueError):
            self.baseline(self.ref(self.proposal))
        ref = self.ref(self.synthetic)
        position = self.baseline(ref)
        audit = position.pop("review")
        self.assertEqual(position, action_log.cursor(self.data))
        self.assertEqual(audit["sha256"], ref[1])
        report, archive = preflight.backup(f.root, f.mac, f.pub, f.pin, review=ref)
        self.assertEqual(report["historical_review"], audit)
        self.assertEqual(report["unmatched_decisions"], 0)
        self.assertFalse(report["handoff_ready"])
        self.assertEqual(json.loads((archive / "manifest.json").read_text())["report"], report)
        self.assertIsNone(f.backup()[1])

    def test_tamper_or_reuse(self):
        ref = self.ref(self.synthetic)
        ref[0].write_bytes(ref[0].read_bytes()+b" ")
        with self.assertRaises(ValueError):
            self.baseline(ref)
        for field in ("reviewed", "line", "start", "end", "occurrence", "match",
                      "rowid", "row_sha256", "line_sha256", "row_number"):
            doc = deepcopy(self.synthetic)
            doc["bindings"][0][field] = False
            with self.assertRaises(ValueError, msg=field):
                self.baseline(self.ref(doc))
        for edits in ([0], [0, 0], [1, 0], [0, 1, 1]):
            doc = deepcopy(self.synthetic)
            doc["bindings"] = [doc["bindings"][i] for i in edits]
            with self.assertRaises(ValueError):
                self.baseline(self.ref(doc))
        ref = self.ref(self.synthetic)
        ref[0].chmod(0o644)
        with self.assertRaises(ValueError):
            self.baseline(ref)

    def test_stale(self):
        ref = self.ref(self.synthetic)
        for data in (self.data+b"\n", self.data.replace(b"PM", b"AM"), self.data.replace(b"\n", b"\r\n")):
            with self.assertRaises(ValueError):
                review.verify(ref, data, self.actions, self.ids)
        for index in (1, -1):
            rows = deepcopy(self.actions)
            rows[index]["reason"] += " revised"
            with self.assertRaises(ValueError):
                review.verify(ref, self.data, rows, self.ids)
        with closing(sqlite3.connect(self.root / "portfolio.db")) as db, db:
            db.execute("UPDATE actions SET rowid=900 WHERE rowid=400")
        with self.assertRaises(ValueError):
            self.baseline(ref)
        with self.assertRaises(ValueError):
            preflight.reconcile(self.fixture.mac, self.fixture.pub, self.fixture.pin, review=ref)

    def test_legacy_shape_only(self):
        text = "x"*677
        line = f"- 2:00 PM PT · {text}\n".encode()
        row = dict(self.actions[0], summary=text[:600], kind="note", reason="")
        proposed = review.propose(line, [row], [9])
        self.assertEqual(proposed["bindings"][0]["match"], "legacy-600")
        self.assertEqual(action_log.unmatched(line, [row]), 1)
        proposed.update(reviewer="test", reviewed_at="2026-01-01T00:00:00Z")
        proposed["bindings"][0]["reviewed"] = True
        ref = self.ref(proposed)
        self.assertEqual(review.verify(ref, line, [row], [9])["occurrences"], 1)
        with self.assertRaises(ValueError):
            review.verify(ref, line[:-2]+b"z\n", [row], [9])
        reserved = f"- 1:00 PM PT · [note/demo0] {text[:600]}\n".encode()
        for data, rows in ((line*2, [row]), (reserved+line, [row]), (line, [row, row]),
                           (line, [row, dict(row, summary=text, kind="policy")]),
                           (line, [dict(row, summary=text[:599])]),
                           (line, [dict(row, summary=text[:601])])):
            with self.assertRaises(ValueError):
                review.propose(data, rows, list(range(len(rows))))

    def test_isolated_cli_import_and_binding(self):
        import os
        from pathlib import Path
        import subprocess
        import sys

        f = self.fixture
        cloud = f.root / ".portfolio-cloud"
        cloud.mkdir()
        for name, value in dict(owner="fixture", writer="fixture", publisher="a"*64,
                                site="https://fixture.invalid").items():
            (cloud / name).write_text(value)
        path, pin = self.ref(self.synthetic)
        script = Path(__file__).resolve().parents[1] / "pace-governor/log.py"
        code = """
import base64, gzip, hashlib, hmac, io, json, os, runpy, sqlite3, sys, urllib.request
from pathlib import Path
from cryptography.hazmat.primitives.ciphers.aead import AESGCM

cloud = Path.home() / ".portfolio-cloud"
db = sqlite3.connect(Path(os.environ["PORTFOLIO_HOME"])/"portfolio.db")
db.row_factory = sqlite3.Row
rows = [dict(r) for r in db.execute("select * from actions order by rowid")]
raw = json.dumps(dict(rows=dict(actions=rows))).encode()
version = hmac.new(b"fixture", raw, "sha256").hexdigest()
key = AESGCM(hashlib.sha256(b"data:fixture").digest())
nonce = os.urandom(12)
packet = dict(version=version, data=base64.b64encode(
    nonce + key.encrypt(nonce, gzip.compress(raw), version.encode())).decode())
pos = dict(epoch=1, sequence=3, version=version)
binding = dict(pos, pending=None, site="https://fixture.invalid/snapshot",
               publisherHash=hashlib.sha256(b"a"*64).hexdigest())
journal = sqlite3.connect(cloud / "ownership.db")
journal.execute("CREATE TABLE binding(id INTEGER PRIMARY KEY, document TEXT)")
journal.execute("INSERT INTO binding VALUES (1,?)", (json.dumps(binding),))
journal.commit()
def respond(req, **kwargs):
    assert req.full_url in (binding["site"], binding["site"]+"?probe")
    result = io.BytesIO(json.dumps(pos if req.full_url.endswith("?probe") else packet).encode())
    result.status = 200
    return result
urllib.request.urlopen = respond
sys.argv = sys.argv[1:]
sys.path.insert(0, str(Path(sys.argv[0]).parent))
runpy.run_path(sys.argv[0], run_name="__main__")
"""
        subprocess.run([sys.executable, "-I", "-B", "-c", code, script, "--enable-convex-actions",
                        "--review-file", path, "--review-sha256", pin], cwd=f.root,
                       env=dict(HOME=str(f.root), PORTFOLIO_HOME=str(self.root), PORTFOLIO_REPORTS=str(f.gov),
                                PATH=os.environ["PATH"]), check=True, timeout=10)
        with closing(sqlite3.connect(cloud / "ownership.db")) as db:
            binding = json.loads(db.execute("select document from binding").fetchone()[0])
        self.assertEqual(binding["historicalReview"]["sha256"], pin)
        self.assertEqual(binding["decisions"], action_log.cursor(self.data))
        self.assertEqual((f.gov / "decisions.md").read_bytes(), self.data)
