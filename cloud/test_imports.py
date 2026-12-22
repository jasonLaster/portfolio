"""Exact legacy occurrence coverage and append-only decision offsets."""
from contextlib import closing
from pathlib import Path
import sqlite3
import tempfile
import unittest

import action_log
import preflight
from recover import SCHEMA


class History(unittest.TestCase):
    def test_baseline(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            gov = root / "reports"
            gov.mkdir()
            text = "x" * 620
            path = gov / "decisions.md"
            line = f"- 1:00 PM PT · {text}\n"
            tag = f"- 1:00 PM PT · [note/demo] {text}\n"
            row = dict(ts=100, kind="note", ws="demo", summary=text, reason="", dir="", by="governor")
            with closing(sqlite3.connect(root / "portfolio.db")) as db, db:
                db.execute("CREATE TABLE actions (" + SCHEMA["actions"] + ")")
                db.executemany("INSERT INTO actions VALUES (?,?,?,?,?,?,?)", [tuple(row.values())]*2)
            accepted = [row, row]
            path.write_text(tag + line)
            position = action_log.baseline(root, gov, accepted)
            self.assertIsNone(action_log.next_import(path.read_bytes(), position, "demo"))
            for data in (tag + line*2, tag + line.replace(text, text+"A"), tag + line[:-1]):
                path.write_text(data)
                with self.assertRaises((RuntimeError, ValueError)):
                    action_log.baseline(root, gov, accepted)
            self.assertEqual(preflight.decisions((line*3).encode(), accepted), 1)
            self.assertEqual(preflight.decisions(line.encode(), [dict(row, summary=text[:600])]), 1)
            path.write_text(tag + line*3)
            first = action_log.next_import(path.read_bytes(), position, "demo")
            second = action_log.next_import(path.read_bytes(), first[2]["position"], "demo")
            self.assertNotEqual(first[0], second[0])
            self.assertEqual(first[1]["summary"], text)
            self.assertEqual(first[0], action_log.next_import(path.read_bytes(), position, "demo")[0])
            with self.assertRaises(RuntimeError):
                action_log.next_import(path.read_bytes()[1:], position, "demo")
