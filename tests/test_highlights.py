"""Panorama highlights: segment numbers match the memo's analysis; server routes answer."""
import unittest
from pathlib import Path

from billpay.analysis import _build
from billpay.highlights import SEGMENTS, build
from billpay.io import load_folder
from tests.needs_data import module_requires_data

module_requires_data()

DATA = Path(__file__).resolve().parent.parent / "data"


class HighlightsTest(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.ds = load_folder(str(DATA))
        cls.V = _build(cls.ds)[0].v

    def test_segment_lapse_matches_analysis(self):
        self.assertEqual(build(self.ds, "all")["kpis"]["lapse_rate"], self.V("states.lapse_rate_matured"))
        for seg in ("offer", "mid", "small"):
            k = build(self.ds, seg)["kpis"]
            self.assertAlmostEqual(k["lapse_rate"], self.V("seg.%s.lapse_rate" % seg), places=3)

    def test_segments_partition_the_portfolio(self):
        d = build(self.ds, "all")
        n = {s["id"]: s["n"] for s in d["segments"]}
        self.assertEqual(n["offer"] + n["mid"] + n["small"], n["all"])
        parts = sum(build(self.ds, s)["kpis"]["lapsed"] for s in ("offer", "mid", "small"))
        self.assertEqual(parts, d["kpis"]["lapsed"])

    def test_dashboard_alarm_matches(self):
        k = build(self.ds, "all")["kpis"]
        self.assertEqual(k["inactive_30d"], self.V("dashboard.inactive_30d"))
        self.assertEqual(k["inactive_30d"] - k["false_alarms"], self.V("dashboard.inactive_by_state.LAPSED"))

    def test_mid_friction_buckets_match_memo(self):
        bars = {b["id"]: b for b in build(self.ds, "mid")["slides"]}["friction"]["chart"]["bars"]
        self.assertAlmostEqual(bars[0]["value"], self.V("mid.first90.not_auto_lt10.lapse_rate"), places=3)
        self.assertAlmostEqual(bars[2]["value"], self.V("mid.first90.not_auto_gt20.lapse_rate"), places=3)

    def test_slides_complete_in_both_languages(self):
        for lang in ("es", "en"):
            d = build(self.ds, "mid", lang)
            self.assertEqual(len(d["slides"]), 9)
            for s in d["slides"]:
                for key in ("id", "kicker", "value", "title", "chart", "tab"):
                    self.assertTrue(s.get(key), (lang, s["id"], key))
        self.assertIn("Month", build(self.ds, "all", "en")["slides"][-1]["value"])

    def test_unknown_segment_falls_back(self):
        self.assertEqual(build(self.ds, "nope")["segment"], "all")
        self.assertEqual(set(SEGMENTS), {"all", "offer", "mid", "small"})


if __name__ == "__main__":
    unittest.main()
