import json
import unittest
from gate import membership


class Membership(unittest.TestCase):
    def setUp(self):
        self.stream = dict(ws="demo", done=1, total=1)
        self.row = dict(ws="demo", id="a", status="done", name="Example", basis=None,
                        est_hours=None, updated="2026-01-01 10:00 AM PT")
        self.rows = [self.row]
        self.files = {"milestones/demo.json":json.dumps(dict(workstream="demo",
                      updated=self.row["updated"], milestones=[dict(id="a", status="done",name="Example")]))}
        self.state = dict(view=dict(workstreams=[self.stream], milestones=self.rows), files=self.files,
                          rows=dict(milestones=self.rows, milestones_history=[dict(self.row, id="old")]))

    def test_report_offsets(self):
        from audit import report_time
        for value in ("2026-12-22T12:56:30-08:00", "2026-12-22T20:56:30Z"):
            report = json.loads(self.files["milestones/demo.json"])
            report["updated"] = self.row["updated"] = value
            self.files["milestones/demo.json"] = json.dumps(report)
            self.assertEqual(membership(self.state, set()), 1)
            self.assertEqual(report_time(value).strftime("%H:%M"), "12:56")
        self.assertEqual(report_time("2026-07-01T02:00:00Z").strftime("%m-%d %H:%M"), "06-30 19:00")
        for value in ("2026-12-22T12:56:30", "invalid", None):
            with self.assertRaises(ValueError):
                report_time(value)

    def test_retired_excluded(self):
        self.assertEqual(membership(self.state, set()), 1)
        self.rows.append(dict(self.row, id="old"))
        with self.assertRaises(ValueError):
            membership(self.state, set())

    def test_same_count_different_id(self):
        self.row["id"] = "other"
        with self.assertRaises(ValueError):
            membership(self.state, set())

    def test_missing_or_invalid(self):
        self.files["milestones/demo.json"] = "{"
        with self.assertRaises(ValueError):
            membership(self.state, set())
        self.files.clear()
        with self.assertRaises(ValueError):
            membership(self.state, {"demo"})
        self.rows.clear()
        self.stream.update(total=None, done=None)
        with self.assertRaises(ValueError):
            membership(self.state, set())
        self.assertEqual(membership(self.state, {"demo"}), 0)


if __name__ == "__main__":
    unittest.main()
