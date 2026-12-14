"""At-risk worklist: who is listed, why, in which order, and safe CSV output."""
import csv
import os
import shutil
import tempfile
import unittest
from datetime import datetime, timedelta

from billpay.atrisk import COLUMNS, at_risk, write_at_risk
from tests.test_matching import load

_seq = [0]


def payments(cid, n, unlinked, start, end, origin="SINGLE", per_file=None, provider="PROV_B"):
    """n settled payments spread from start to end; the first `unlinked` have no AUTO link."""
    pays, allocs = [], []
    a, b = datetime.strptime(start, "%Y-%m-%d"), datetime.strptime(end, "%Y-%m-%d")
    step = (b - a) / max(1, n - 1) if n > 1 else timedelta(0)
    for i in range(n):
        _seq[0] += 1
        pid = "PAY-%06d" % _seq[0]
        created = (a + step * i).replace(hour=10)
        batch = ""
        if per_file:
            batch = "BAT-%s-%s-%d" % (cid, start, i // per_file)
        pays.append({"payment_id": pid, "company_id": cid,
                     "created_at": created.strftime("%Y-%m-%d %H:%M:%S"),
                     "origin": origin, "batch_id": batch, "provider": provider,
                     "amount_mxn": "%d.%02d" % (1000 + _seq[0], i % 100)})
        if i >= unlinked:
            allocs.append({"payment_id": pid, "obligation_id": "OBL-%06d" % _seq[0],
                           "allocated_mxn": "1.00", "method": "AUTO",
                           "allocated_at": created.strftime("%Y-%m-%d %H:%M:%S")})
    return pays, allocs


def economics(cid, monthly):
    return [{"company_id": cid, "month": m, "contribution_mxn": "%.2f" % monthly}
            for m in ("2026-04", "2026-05", "2026-06")]


def build(test):
    comps, pays, allocs, econ = [], [], [], []

    def add(cid, q1, q2, contrib, **company):
        comps.append(dict({"company_id": cid, "activated_at": "2025-03-01 10:00:00",
                           "employee_band": "51-250", "finance_team_size": "4"}, **company))
        for spec, (s, e) in ((q1, ("2026-01-05", "2026-03-28")), (q2, ("2026-04-10", "2026-06-28"))):
            if spec:
                n, u = spec[0], spec[1]
                kw = spec[2] if len(spec) > 2 else {}
                p, a = payments(cid, n, u, s, e, **kw)
                pays.extend(p)
                allocs.extend(a)
        econ.extend(economics(cid, contrib))

    add("CMP-10010", (10, 3), (10, 3), 1000, erp_type="=HYPERLINK(X)")     # high only
    add("CMP-10012", (10, 0), (20, 3), 5000)                              # rising only
    add("CMP-10014", (10, 1), (10, 1), 9000)                              # calm
    add("CMP-10016", (10, 5), (10, 5), 9000, employee_band="11-50",
        finance_team_size="2")                                            # small
    add("CMP-10018", (10, 5), None, 9000)                                 # lapsed
    add("CMP-10020", None, (2, 2), 9000, employee_band="1-10",
        finance_team_size="3")                                            # too few payments
    add("CMP-10022", None, (10, 5), 9000, activated_at="2026-02-01 10:00:00")  # immature
    add("CMP-10024", (6, 0, {"origin": "BULK_FILE", "per_file": 1}),
        (12, 1, {"origin": "BULK_FILE", "per_file": 3, "provider": "PROV_A"}), 2000)  # bulk growth
    return load(test, companies=comps, payments=pays, payment_allocations=allocs,
                monthly_economics=econ)


class AtRiskTests(unittest.TestCase):

    @classmethod
    def setUpClass(cls):
        cls._holder = unittest.TestCase()
        cls.ds = build(cls._holder)
        cls.rows = at_risk(cls.ds)
        cls.by_id = {r["company_id"]: r for r in cls.rows}

    @classmethod
    def tearDownClass(cls):
        cls._holder.doCleanups()

    def test_who_is_listed(self):
        self.assertEqual(set(self.by_id), {"CMP-10010", "CMP-10012", "CMP-10024"})

    def test_high_threshold(self):
        r = self.by_id["CMP-10010"]
        self.assertAlmostEqual(r["unlinked_90d"], 0.3)
        self.assertIn("high", r["risk_flags"])
        self.assertNotIn("rising", r["risk_flags"])
        self.assertEqual(r["unlinked_q1"], 0.3)
        self.assertEqual(r["unlinked_count_q2"], 3)

    def test_rising_threshold(self):
        r = self.by_id["CMP-10012"]
        self.assertAlmostEqual(r["unlinked_q2"], 0.15)
        self.assertIn("rising: +15 points", r["risk_flags"])
        self.assertNotIn("high", r["risk_flags"])

    def test_bulk_growth_flag_and_action(self):
        r = self.by_id["CMP-10024"]
        self.assertIn("bulk files growing: 1.0 -> 3.0", r["risk_flags"])
        self.assertEqual(r["main_provider"], "PROV_A")
        self.assertIn("BULK_FILE_V2", r["suggested_action"])
        self.assertIn("Provider A", r["suggested_action"])

    def test_below_thresholds_small_lapsed_immature_and_thin_are_excluded(self):
        for cid in ("CMP-10014", "CMP-10016", "CMP-10018", "CMP-10020", "CMP-10022"):
            self.assertNotIn(cid, self.by_id)

    def test_sorted_by_money_at_stake_times_risk(self):
        priorities = [r["priority"] for r in self.rows]
        self.assertEqual(priorities, sorted(priorities, reverse=True))
        self.assertEqual(self.rows[0]["company_id"], "CMP-10012")  # 15,000 x 0.30
        self.assertAlmostEqual(self.by_id["CMP-10012"]["priority"], 15000 * 0.30, places=2)
        self.assertAlmostEqual(self.by_id["CMP-10010"]["contribution_3m_mxn"], 3000.0)

    def test_minutes_estimate(self):
        r = self.by_id["CMP-10010"]
        # 3 unlinked payments in 90 days -> 1 a month x minutes per link (50 by default).
        self.assertAlmostEqual(r["est_minutes_month"], 50.0)

    def test_csv_injection_is_neutralised_but_numbers_are_not(self):
        folder = tempfile.mkdtemp()
        self.addCleanup(shutil.rmtree, folder, True)
        path = os.path.join(folder, "out", "at_risk.csv")
        rows = list(self.rows)
        rows.append(dict(self.by_id["CMP-10010"], company_id="@CMP", main_provider="+P",
                         suggested_action="-call", contribution_3m_mxn=-500.0,
                         priority=0.0))
        write_at_risk(rows, path)
        with open(path, newline="", encoding="utf-8") as handle:
            out = list(csv.DictReader(handle))
        self.assertEqual(list(out[0].keys()), COLUMNS)
        first = {r["company_id"]: r for r in out}
        self.assertEqual(first["CMP-10010"]["erp_type"], "'=HYPERLINK(X)")
        odd = first["'@CMP"]
        self.assertEqual(odd["main_provider"], "'+P")
        self.assertEqual(odd["suggested_action"], "'-call")
        self.assertEqual(odd["contribution_3m_mxn"], "-500.0")


if __name__ == "__main__":
    unittest.main()
