"""Checks every measure against numbers worked out by hand from the fixture.
Run: python3 -m unittest discover -s tests"""
import os
import sys
import unittest

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
from tests.make_fixture import build  # noqa: E402
from aeo.load import Export  # noqa: E402
from aeo import metrics as M, analysis as A  # noqa: E402


class FixtureTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.ex = Export(build())
        cls.p1 = A.window(cls.ex, "P1")
        cls.p2 = A.window(cls.ex, "Period 2")
        cls.b = A.in_window(cls.ex.answers, cls.p1)
        cls.c = A.in_window(cls.ex.answers, cls.p2)

    def test_dedupe_and_plan(self):
        self.assertEqual(self.ex.raw_rows, 12)
        self.assertEqual(self.ex.unique, 10)            # duplicate excess 2
        self.assertEqual(len(self.ex.planned), 16)
        self.assertEqual(len(self.ex.missing_keys), 6)  # 16 planned - 10 observed

    def test_collection(self):
        col = M.collection(self.b, A.planned_count(self.ex, self.p1))
        self.assertEqual((col["planned"], col["observed"], col["successful"], col["errors"], col["missing"]), (8, 5, 4, 1, 3))
        self.assertAlmostEqual(col["coverage"], 62.5)
        self.assertAlmostEqual(col["successful_coverage"], 50.0)
        self.assertAlmostEqual(col["error_rate"], 20.0)

    def test_visibility_position_sentiment(self):
        own = M.brand(self.b, "Own", {"own.example"})
        self.assertAlmostEqual(own["visibility"], 50.0)            # a1, a5 of 4 successful
        self.assertAlmostEqual(own["avg_position"], 1.5)           # (1+2)/2, absence not zero
        self.assertAlmostEqual(own["first_position_rate"], 25.0)   # 1 of 4 successful
        self.assertAlmostEqual(own["first_position_conditional"], 50.0)
        self.assertAlmostEqual(own["negative_rate"], 50.0)
        self.assertAlmostEqual(own["net_sentiment"], 0.0)
        self.assertAlmostEqual(own["negative_answer_rate"], 25.0)
        self.assertAlmostEqual(own["citation_coverage"], 25.0)     # only a1 cites own
        cur = M.brand(self.c, "Own")
        self.assertAlmostEqual(cur["visibility"], 75.0)            # a6,a7,a8 of a6,a7,a8,a10
        self.assertAlmostEqual(cur["negative_rate"], 100 * 2 / 3)

    def test_share_of_voice(self):
        sov = M.share_of_voice(self.b, ["Own", "Rival"])
        self.assertAlmostEqual(sov["Own"], 40.0)                   # 2 of 5 mentions
        self.assertAlmostEqual(sov["Own"] + sov["Rival"], 100.0)

    def test_citations(self):
        c = M.citations(self.b, {"own.example"}, self.ex.sources)
        self.assertEqual(c["references"], 5)                       # repeats counted
        self.assertEqual(c["unique_occurrences"], 4)               # (a1, own) once
        self.assertEqual(c["distinct_urls"], 3)
        self.assertAlmostEqual(c["owned_reference_share"], 40.0)
        self.assertAlmostEqual(c["any_citation_coverage"], 75.0)
        # engine balanced: EngA 2/4 = 50%, EngB 0/1 = 0% -> 25%, 2 engines
        self.assertAlmostEqual(c["engine_balanced_owned_reference_share"], 25.0)
        self.assertEqual(c["engines_contributing"], 2)

    def test_matched_cells(self):
        m = M.matched_cells(self.b, self.c, lambda r: "Own" in r["men"])
        # cells with a success in both windows:
        #   (p1, EngA): P1 a1 yes, a5 yes = 1.0; P2 a6 yes, a10 no = 0.5
        #   (p1, EngB): P1 a2 no = 0.0;          P2 a7 yes = 1.0
        # (p2, EngB) has no P2 success and (p2, EngA) no P1 success: excluded
        self.assertEqual(m["cells"], 2)
        self.assertAlmostEqual(m["base"], 50.0)
        self.assertAlmostEqual(m["current"], 75.0)
        self.assertAlmostEqual(m["change"], 25.0)
        self.assertEqual(m["excluded"], 2)

    def test_zero_denominator_is_unavailable(self):
        self.assertIsNone(M.brand([], "Own")["visibility"])
        self.assertIsNone(M.brand(self.b, "Nobody")["avg_position"])

    def test_checks_pass(self):
        status = {c["check"]: c["status"] for c in self.ex.checks}
        self.assertEqual(status["Duplicate export rows"], "pass")
        self.assertEqual(status["Observations match the plan"], "pass")

    def test_change_date_finds_step(self):
        rows = []
        for i in range(60):
            d = f"2026-03-{1 + i % 30:02d}" if i < 30 else f"2026-04-{1 + i % 30:02d}"
            for k in range(10):
                neg = (k < 1) if i < 30 else (k < 4)
                rows.append({"ok": True, "d": d, "men": {"Own": (1, "negative" if neg else "positive", "fit")}})
        cd = A.change_date(rows, lambda r: r["men"]["Own"][1] == "negative", lambda r: True)
        self.assertEqual(cd["date"], "2026-04-01")
        self.assertAlmostEqual(cd["before"], 10.0)
        self.assertAlmostEqual(cd["after"], 40.0)


if __name__ == "__main__":
    unittest.main()
