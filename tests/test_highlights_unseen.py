"""The Panorama opens on a packet the app has never seen.

A slide that the packet cannot support (no offer cohort, no matching sessions...) is left
out; the view never fails. This is what the session's "your app on companies you have not
seen" exercises.
"""
import os
import sys
import unittest

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)

import fixtures as fx  # noqa: E402
from test_reference_match import random_packet  # noqa: E402

from billpay.highlights import SEGMENTS, build  # noqa: E402
from billpay.io import load_folder  # noqa: E402


class UnseenPacketPanorama(unittest.TestCase):
    def test_every_segment_and_language_builds(self):
        ds = load_folder(fx.write_packet(self, **random_packet(7, 120)))
        for seg in SEGMENTS:
            for lang in ("es", "en"):
                with self.subTest(seg=seg, lang=lang):
                    with self.assertLogs("billpay.highlights", level="WARNING"):
                        out = build(ds, seg, lang)
                    self.assertGreaterEqual(len(out["slides"]), 3)
                    self.assertEqual(out["slides"][0]["id"], "alarm")
                    self.assertIn("lapse_rate", out["kpis"])


if __name__ == "__main__":
    unittest.main()
