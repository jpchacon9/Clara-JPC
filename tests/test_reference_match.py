"""Dual implementation guardrail: billpay.review must equal tests/reference_review.py.

The reference was written from Annex 1 before reading billpay. Strings are
compared exactly (same rounding was chosen independently); if a future change
makes them differ only by rounding, `within_one_last_decimal` documents the
tolerance Annex 1 allows, but the test still reports every difference.
"""
import os
import random
import sys
import unittest
from datetime import date, datetime, timedelta
from decimal import Decimal

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)
sys.path.insert(0, os.path.dirname(HERE))

import fixtures as fx  # noqa: E402
from reference_review import COLUMNS, reference_review  # noqa: E402


def within_one_last_decimal(a, b):
    if a == b:
        return True
    if not a or not b:
        return False
    places = max(len(a.split(".")[-1]), len(b.split(".")[-1]))
    return abs(Decimal(a) - Decimal(b)) <= Decimal(1).scaleb(-places)


def differences(got, ref):
    diffs = []
    for cid in sorted(set(got) | set(ref)):
        if cid not in got or cid not in ref:
            diffs.append((cid, "row", got.get(cid), ref.get(cid)))
            continue
        for col in COLUMNS:
            if got[cid][col] != ref[cid][col]:
                diffs.append((cid, col, got[cid][col], ref[cid][col]))
    return diffs


class MatchMixin:
    def assertSameReview(self, got, ref):
        diffs = differences(got, ref)
        self.assertEqual(diffs, [], "billpay vs reference differ (cid, col, billpay, ref): %s"
                         % diffs[:20])



from tests.needs_data import requires_data  # noqa: E402


@requires_data
class TestReferenceMatchRealData(MatchMixin, unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.got = fx.run_billpay(fx.DATA)
        cls.ref = reference_review(fx.DATA)

    def test_same_companies(self):
        self.assertEqual(set(self.got), set(self.ref))
        self.assertEqual(len(self.got), 1200)

    def test_all_columns_exact(self):
        self.assertSameReview(self.got, self.ref)

    def test_tolerance_helper(self):
        self.assertTrue(within_one_last_decimal("0.667", "0.666"))
        self.assertFalse(within_one_last_decimal("0.667", "0.665"))
        self.assertFalse(within_one_last_decimal("", "0.000"))
        self.assertTrue(within_one_last_decimal("10.01", "10.00"))


def _ts(rng, around):
    """A timestamp near one of the window edges, often exactly on it."""
    edge = rng.choice(around)
    offset = rng.choice([0, 0, -1, 1, -86400, 86400, rng.randint(-40 * 86400, 40 * 86400)])
    return (edge + timedelta(seconds=offset)).strftime("%Y-%m-%d %H:%M:%S")


def _day(rng, around):
    edge = rng.choice(around)
    return (edge + timedelta(days=rng.choice([0, -1, 1, rng.randint(-60, 60)]))).isoformat()


def random_packet(seed, n=150):
    rng = random.Random(seed)
    edges_dt = [datetime(2026, 1, 8), datetime(2026, 4, 1), datetime(2026, 5, 1),
                datetime(2026, 7, 1), datetime(2026, 7, 5, 23, 59, 59), datetime(2026, 7, 6)]
    edges_d = [date(2026, 4, 1), date(2026, 5, 1), date(2026, 6, 1), date(2026, 6, 30),
               date(2026, 7, 1), date(2026, 3, 31)]
    t = {k: [] for k in ("companies", "obligations", "payments", "payment_allocations",
                         "data_coverage", "monthly_economics")}
    for i in range(n):
        cid = "SYN-%04d" % i
        act = _ts(rng, [datetime(2026, 1, 8), datetime(2025, 9, 1)])
        t["companies"].append(fx.company(cid, act))
        for _ in range(rng.randint(0, 3)):
            start = _day(rng, edges_d + [date(2025, 1, 1)])
            end = _day(rng, edges_d + [date(2026, 7, 5)])
            t["data_coverage"].append(fx.coverage(
                cid, start, end, status=rng.choice(["COMPLETE"] * 4 + ["PARTIAL", "DISCONNECTED"]),
                source=rng.choice(["SAT_SYNC", "ERP_SYNC"])))
        for _ in range(rng.randint(0, 6)):
            t["obligations"].append(fx.obligation(
                cid, _day(rng, edges_d), "%d.%02d" % (rng.randint(0, 50000), rng.randint(0, 99)),
                rng.choice(["BILLPAY", "OUTSIDE", "UNKNOWN", ""]),
                obligation_type=rng.choice(["SUPPLIER_INVOICE", "GOV_RCV_INFONAVIT"])))
        for j in range(rng.randint(0, 6)):
            pid = "%s-P%d" % (cid, j)
            t["payments"].append(fx.payment(cid, _ts(rng, edges_dt),
                                            rng.choice(["SETTLED"] * 5 + ["REJECTED"]), pid))
            for _ in range(rng.choice([0, 1, 1, 2])):
                t["payment_allocations"].append(fx.allocation(
                    pid, rng.choice(["AUTO", "AUTO", "MANUAL"]),
                    allocated_at=_ts(rng, edges_dt)))
        for m in rng.sample(["2026-02", "2026-03", "2026-04", "2026-05", "2026-06", "2026-07"],
                            rng.randint(0, 5)):
            t["monthly_economics"].append(fx.economics(
                cid, m, "%d.%02d" % (rng.randint(-3000, 3000), rng.randint(0, 99))))
    return t


class TestReferenceMatchSynthetic(MatchMixin, unittest.TestCase):
    def check(self, seed):
        folder = fx.write_packet(self, **random_packet(seed))
        got, ref = fx.run_billpay(folder), reference_review(folder)
        self.assertEqual(len(got), 150)
        self.assertSameReview(got, ref)
        return got

    def test_random_packets_near_every_edge(self):
        states = set()
        for seed in (1, 2, 3, 4, 5):
            with self.subTest(seed=seed):
                got = self.check(seed)
                states |= {r["retention_state"] for r in got.values()}
        # the generator exercises all five states
        self.assertEqual(states, {"IMMATURE", "ACTIVE", "INSUFFICIENT_DATA", "NOT_DUE", "LAPSED"})

    def test_hand_written_mixed_packet(self):
        t = fx.merge(fx.lapsed_base("A"), fx.lapsed_base("B"), {
            "companies": [fx.company("C", "2026-01-08 00:00:00")],
            "payments": [fx.payment("A", "2026-05-01 00:00:00", payment_id="PA"),
                         fx.payment("A", "2026-07-01 00:00:00", payment_id="PA2"),
                         fx.payment("B", "2026-06-01 00:00:00", payment_id="PB2"),
                         fx.payment("B", "2026-04-15 00:00:00", payment_id="PB")],
            "payment_allocations": [fx.allocation("PB", "MANUAL")],
            "monthly_economics": [fx.economics("A", "2026-04", "1.005")],
        })
        folder = fx.write_packet(self, **t)
        got, ref = fx.run_billpay(folder), reference_review(folder)
        self.assertSameReview(got, ref)
        self.assertEqual({k: v["retention_state"] for k, v in got.items()},
                         {"A": "ACTIVE", "B": "LAPSED", "C": "IMMATURE"})


if __name__ == "__main__":
    unittest.main()
