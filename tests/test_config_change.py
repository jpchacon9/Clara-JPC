"""Live change demo: every cut lives in billpay.config.Config; moving one moves
exactly the companies it should, and nothing else.

    from billpay.config import Config
    cfg = Config().with_changes(active_from=datetime(2026, 6, 1))
    review(ds, cfg)
"""
import dataclasses
import os
import sys
import unittest
from collections import Counter
from datetime import datetime

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)
sys.path.insert(0, os.path.dirname(HERE))

import fixtures as fx  # noqa: E402
from billpay.config import DEFAULT, Config  # noqa: E402
from billpay.io import load_folder  # noqa: E402
from billpay.review import review  # noqa: E402


def as_map(rows):
    return {r.company_id: r.as_csv() for r in rows}


def settled_between(start, end, at_least=2):
    """Companies with at least `at_least` distinct settled payments created in [start, end]."""
    ids = {}
    for p in fx.read_csv(os.path.join(fx.DATA, "payments.csv")):
        if (p["status"] == "SETTLED"
                and start <= datetime.strptime(p["created_at"], "%Y-%m-%d %H:%M:%S") <= end):
            ids.setdefault(p["company_id"], set()).add(p["payment_id"])
    return {c for c, s in ids.items() if len(s) >= at_least}



from tests.needs_data import requires_data  # noqa: E402


@requires_data
class TestConfigChangeOnRealData(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.ds = load_folder(fx.DATA)
        cls.base = as_map(review(cls.ds))

    def states(self, rows):
        return Counter(r["retention_state"] for r in rows.values())

    def test_default_config_is_the_live_rule(self):
        self.assertEqual(Config(), DEFAULT)
        self.assertEqual(DEFAULT.active_min_payments, 2)
        self.assertEqual(as_map(review(self.ds, Config())), self.base)

    def test_back_to_annex_1_one_payment(self):
        """active_min_payments 2 -> 1: only companies with exactly one settled payment in the
        window move, all of them to ACTIVE, and no other column changes."""
        start, end = DEFAULT.active_from, DEFAULT.active_to
        one = settled_between(start, end, 1) - settled_between(start, end, 2)
        new = as_map(review(self.ds, DEFAULT.with_changes(active_min_payments=1)))
        moved = {c for c in self.base if new[c]["retention_state"] != self.base[c]["retention_state"]}
        mature = {c for c in self.base if self.base[c]["retention_state"] != "IMMATURE"}
        self.assertEqual(moved, one & mature)
        self.assertEqual({new[c]["retention_state"] for c in moved}, {"ACTIVE"})
        for cid, row in self.base.items():
            for col in ("billpay_share_3m", "not_auto_matched_share_3m", "contribution_3m_mxn"):
                self.assertEqual(new[cid][col], row[col])
        self.assertEqual(self.states(new), Counter({"ACTIVE": 540, "IMMATURE": 300, "LAPSED": 240,
                                                    "NOT_DUE": 90, "INSUFFICIENT_DATA": 30}))

    def test_with_changes_returns_new_config_and_leaves_default(self):
        cfg = DEFAULT.with_changes(active_from=datetime(2026, 6, 1))
        self.assertEqual(cfg.active_from, datetime(2026, 6, 1))
        self.assertEqual(DEFAULT.active_from, datetime(2026, 5, 1))
        with self.assertRaises(dataclasses.FrozenInstanceError):
            DEFAULT.active_from = datetime(2026, 6, 1)

    def test_moving_active_from_to_june(self):
        cfg = Config().with_changes(active_from=datetime(2026, 6, 1))
        new = as_map(review(self.ds, cfg))
        still_active = settled_between(datetime(2026, 6, 1), datetime(2026, 7, 5, 23, 59, 59))
        moved = set()
        for cid, row in self.base.items():
            old_state, new_state = row["retention_state"], new[cid]["retention_state"]
            if old_state == "ACTIVE" and cid not in still_active:
                moved.add(cid)
                self.assertIn(new_state, {"INSUFFICIENT_DATA", "NOT_DUE", "LAPSED"}, cid)
            else:
                self.assertEqual(new_state, old_state, cid)
            # the other columns do not depend on the ACTIVE window
            for col in ("billpay_share_3m", "not_auto_matched_share_3m", "contribution_3m_mxn"):
                self.assertEqual(new[cid][col], row[col])
        self.assertGreater(len(moved), 0)
        self.assertEqual(self.states(new)["ACTIVE"], self.states(self.base)["ACTIVE"] - len(moved))
        self.assertEqual(self.states(new)["IMMATURE"], 300)

    def test_moving_immature_cut_earlier(self):
        cut = datetime(2025, 12, 1)
        expected = sum(1 for c in fx.read_csv(os.path.join(fx.DATA, "companies.csv"))
                       if datetime.strptime(c["activated_at"], "%Y-%m-%d %H:%M:%S") >= cut)
        new = as_map(review(self.ds, Config().with_changes(immature_from=cut)))
        self.assertEqual(self.states(new)["IMMATURE"], expected)
        self.assertGreater(expected, 300)

    def test_contribution_months(self):
        new = as_map(review(self.ds, Config().with_changes(contribution_months=("2026-06",))))
        self.assertNotEqual(new, self.base)
        for cid in self.base:
            self.assertEqual(new[cid]["retention_state"], self.base[cid]["retention_state"])


class TestConfigChangeSynthetic(unittest.TestCase):
    def test_one_company_moves_from_active_to_lapsed(self):
        t = fx.merge(fx.lapsed_base("X1"),
                     {"payments": [fx.payment("X1", "2026-05-15 10:00:00"),
                                   fx.payment("X1", "2026-06-10 10:00:00")]})
        folder = fx.write_packet(self, **t)
        self.assertEqual(fx.run_billpay(folder)["X1"]["retention_state"], "ACTIVE")
        cfg = Config().with_changes(active_from=datetime(2026, 6, 1))
        self.assertEqual(fx.run_billpay(folder, cfg)["X1"]["retention_state"], "LAPSED")

    def test_requiring_three_due_months(self):
        folder = fx.write_packet(self, **fx.lapsed_base("X1"))  # due in April and May
        cfg = Config().with_changes(not_due_min_months=3)
        self.assertEqual(fx.run_billpay(folder)["X1"]["retention_state"], "LAPSED")
        self.assertEqual(fx.run_billpay(folder, cfg)["X1"]["retention_state"], "NOT_DUE")


if __name__ == "__main__":
    unittest.main()
