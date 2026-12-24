"""Each fault must be caught. Run: python3 -m unittest test_facts (uses a temporary data folder)."""
import json, os, tempfile, unittest

TMP = tempfile.mkdtemp()
os.environ["PORTFOLIO_DATA"] = TMP
import blocks, facts, ui

WS = "demo"

class Checks(unittest.TestCase):
    def setUp(self):
        for folder in ("facts", "views", "milestones"):
            os.makedirs(f"{TMP}/{folder}", exist_ok=True)
        self.figure = {"value": 100, "kind": "measured", "source": "test", "observedAt": facts.now(), "changedAt": facts.now()}
        self.view = {"asOf": facts.now(), "lead": "{n.total} trials, wave 3 on 22 Dec", "health": {"label": "At risk", "basedOn": {"n.total": 100}}}
        self.report = {"updated": facts.now(), "exec": {"now": "100 items"}}
        self.error = None
        self.mentions = [["n.total", r"([\d,]+) items"]]

    def found(self):
        for path, data in ((f"facts/{WS}.json", {"error": self.error, "mentions": self.mentions, "facts": {"n.total": self.figure}}),
                           (f"views/{WS}.json", self.view), (f"milestones/{WS}.json", self.report)):
            with open(f"{TMP}/{path}", "w") as handle:
                json.dump(data, handle)
        return " | ".join(p["level"] + " " + p["text"] for p in facts.check_stream(WS))

    def test_clean(self):
        self.assertEqual(self.found(), "")

    def compose(self, part):
        self.view["blocks"] = [{"title": "Demo", "parts": [part]}]
        return self.found()

    def test_block_checks(self):
        self.assertEqual(self.compose({"share": [["may", "n.total", "good"]]}), "")
        self.assertIn("picture asks for 'n.gone'", self.compose({"share": [["may", "n.gone", "good"]]}))
        self.assertIn("typed numbers (12)", self.compose({"text": "12 good"}))
        self.assertIn("asks for 'n.gone'", self.compose({"text": "{n.gone} good"}))

    def test_blocks_draw_honestly(self):
        fig = lambda **k: {a.replace("_", "."): {"value": v} for a, v in k.items()}
        draw = lambda part, figures: blocks.render([{"title": "Demo", "parts": [part]}], figures, ui.fill)
        zero = draw({"share": [["may", "a", "good"], ["not", "b", "bad"]]}, fig(a=0, b=9))
        self.assertNotIn('<i class="may"', zero)            # zero draws nothing
        self.assertIn("0 good", zero)
        self.assertIn("Not shown", draw({"share": [["may", "gone", "good"]]}, {}))
        groups = {"shift": {"groups": [["Up", "a", "b"], ["Down", "c", "d"]]}}
        self.assertIn("ribbon", "ribbon" if "<path" in draw(groups, fig(a=1, b=4, c=9, d=6)) else "none")
        self.assertIn("Not shown", draw(groups, fig(a=1, b=4, c=9, d=9)))   # totals must match
        lim = draw({"limit": 2, "lim": [["A", "r", "b", "n"], ["B", "s", "b", "n"]]}, fig(r=1.0, s=5.0, b=1, n=20))
        self.assertEqual(lim.count('class="tr past"'), 1)
        self.assertNotIn("<script", draw({"text": "<script>{a}"}, fig(a=1)))

    def test_stale_figure(self):
        self.figure["observedAt"] = "2026-01-01T00:00:00-08:00"
        self.assertIn("fail n.total has not been re-read", self.found())

    def test_typed_number(self):
        self.view["lead"] = "3,626 live"
        self.assertIn("typed numbers (3,626)", self.found())

    def test_unknown_figure(self):
        self.view["lead"] = "{n.gone} live"
        self.assertIn("fail The lead text asks for 'n.gone'", self.found())
        self.assertEqual(ui.fill("{n.gone} live", {}), "? live")

    def test_report_contradicts_figure(self):
        self.report["exec"]["now"] = "101 items"
        self.assertIn("says 101 for n.total", self.found())

    def test_judgment_outlives_figure(self):
        self.figure["value"] = 90
        self.report["exec"]["now"] = "90 items"
        self.assertIn("review it", self.found())

    def test_collector_failure(self):
        self.error = "boom"
        self.assertIn("fail The figure collector failed", self.found())

    def test_old_typed_figure(self):
        self.figure.update(kind="reported", at="2026-01-01 9:00 AM PT")
        self.assertIn("no script behind it", self.found())

    def test_failed_refresh_keeps_last_figures(self):
        self.found()
        facts.GOV, real = TMP, facts.GOV  # no collect/demo.py here
        try:
            facts.refresh(WS)
        finally:
            facts.GOV = real
        data = ui.read_json(f"{TMP}/facts/{WS}.json")
        self.assertEqual(data["facts"]["n.total"]["value"], 100)
        self.assertTrue(data["error"])

    def test_closed_workstream_keeps_final_typed_figures(self):
        self.figure.update(kind="reported", at="2026-01-01 9:00 AM PT")
        facts.closed, real = (lambda ws: True), facts.closed
        try:
            self.assertNotIn("no script behind it", self.found())
        finally:
            facts.closed = real

    def test_missing_time_of_reading(self):
        self.figure["observedAt"] = ""
        self.assertIn("no readable time", self.found())

    def test_typed_without_time(self):
        self.figure["kind"] = "reported"
        self.assertIn("typed with no time", self.found())

    def test_typed_numbers_in_names_and_risks(self):
        self.view["names"] = {"A": "Read all 9,999 trials"}
        self.view["risks"] = ["Only .5% done", "Keep errors under 2%"]
        found = self.found()
        self.assertIn("(9,999)", found)
        self.assertIn("(.5)", found)
        self.assertNotIn("(2)", found)

    def test_collector_warning(self):
        self.figure["warn"] = "No audit.json in wave02"
        self.assertIn("fail No audit.json in wave02", self.found())

    def test_runs_do_not_overlap(self):
        import threading, time
        order = []
        os.makedirs(f"{TMP}/facts", exist_ok=True)
        def run(name):
            with facts.exclusive():
                order.append(name + " in")
                time.sleep(0.05)
                order.append(name + " out")
        threads = [threading.Thread(target=run, args=(n,)) for n in "ab"]
        for t in threads:
            t.start()
        for t in threads:
            t.join()
        self.assertEqual(order[0][0], order[1][0])

class Pages(unittest.TestCase):
    def test_stopped_checks_are_not_all_passed(self):
        os.makedirs(f"{TMP}/facts", exist_ok=True)
        with open(f"{TMP}/facts/checks.json", "w") as handle:
            json.dump({"checkedAt": "2026-01-01T00:00:00-08:00", "problems": []}, handle)
        page = ui.checks_block([])
        self.assertIn("Checks have stopped", page)
        self.assertNotIn("All passed", page)

    def test_blocks_render_with_gaps_between_waves(self):
        figures = {f"errors.wave{n}.{g}": {"value": v} for n, g, v in
                   ((1, "code", 0.7), (1, "model", 3.49), (1, "paper", 5.18), (2, "code", 1.0), (2, "model", 1.2))}
        errors = ui.chart_data({"errors": {"limit": 2, "note": "{errors.wave1.paper}%"}}, figures)[2]
        page = ui.error_chart(errors)
        self.assertIn("5.18% from papers, held", page)
        self.assertIn("5.18%", errors["note"])

    def test_open_sort_and_list_parts(self):
        import blocks
        parts = [{"open": {"label": "Two trials", "hub": ["Both against", "Base"], "left": ["0.84", "A"], "gap": ["Never compared", "x"], "right": ["0.79", "B"],
                           "rows": [{"name": "Today", "left": "Good", "right": "Good"}, {"name": "With a yes", "left": "Good", "middle": "Say it", "right": "Good"}]}},
                 {"sort": [["First", "a", "go", "because {a}"], ["Later", "b", "", "why"]]}, {"list": [["Close {a} gaps", "soon"]]}]
        view = [{"title": "All {b}", "parts": parts}]
        page = blocks.render(view, {"a": {"value": 0}, "b": {"value": 40}}, ui.fill)
        self.assertNotIn("Not shown", page)
        self.assertEqual((page.count('class="hush"'), page.count('class="say"')), (1, 1))
        self.assertIn("width:0.00%", page)   # zero draws nothing
        self.assertIn("All 40", page)
        self.assertEqual(list(blocks.keys(view)), ["a", "b"])
        checked = [text for _, text, digits in blocks.texts(view) if digits]
        self.assertTrue(any("because" in x for x in checked) and not any("0.84" in x for x in checked))

    def test_ask_with_consequence(self):
        page = ui.ask_list([{"text": "Show it?", "detail": "Changes <2 aids", "note": "Not estimated", "ws": "x", "name": "X", "asof": ""}], with_source=False)
        self.assertIn('class="stack"', page)
        self.assertIn("&lt;2 aids", page)

    def test_missing_figures_drop_the_block(self):
        self.assertEqual(ui.chart_data({"errors": {}}, {}), (None, None, None, None))

if __name__ == "__main__":
    unittest.main()
