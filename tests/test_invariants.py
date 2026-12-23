"""Properties that must hold for any packet, checked on data/ and on a synthetic one.

The bases (does the company have a qualifying obligation / payment?) are
recomputed here from the raw CSVs, independently of both implementations.
"""
import os
from collections import defaultdict
import re
import shutil
import subprocess
import sys
import tempfile
import unittest
from datetime import datetime
from decimal import Decimal

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)
sys.path.insert(0, os.path.dirname(HERE))

import fixtures as fx  # noqa: E402
from test_reference_match import random_packet  # noqa: E402

COLUMNS = ["company_id", "retention_state", "billpay_share_3m",
           "not_auto_matched_share_3m", "contribution_3m_mxn"]
STATES = {"IMMATURE", "ACTIVE", "INSUFFICIENT_DATA", "NOT_DUE", "LAPSED"}
CUT = datetime(2026, 1, 8)
SHARE_RE = re.compile(r"^(0\.\d{3}|1\.000)$")
AMOUNT_RE = re.compile(r"^-?\d+\.\d{2}$")


def _dt(s):
    s = s.strip().replace("T", " ")
    return datetime.strptime(s, "%Y-%m-%d %H:%M:%S" if len(s) > 10 else "%Y-%m-%d")


class InvariantsMixin:
    folder = None

    @classmethod
    def load(cls, folder):
        cls.folder = folder
        cls.tmp = tempfile.mkdtemp(prefix="billpay_inv_")
        out = os.path.join(cls.tmp, "company_review.csv")
        subprocess.run([sys.executable, "-m", "billpay", "review", "--data", folder,
                        "--out", out], cwd=fx.REPO, check=True,
                       stdout=subprocess.PIPE, stderr=subprocess.PIPE)
        with open(out, newline="", encoding="utf-8") as fh:
            cls.header_line = fh.readline().rstrip("\r\n")
        cls.rows = fx.read_csv(out)
        cls.by_id = {r["company_id"]: r for r in cls.rows}
        companies = fx.read_csv(os.path.join(folder, "companies.csv"))
        cls.company_ids = [c["company_id"] for c in companies]
        cls.activated = {c["company_id"]: _dt(c["activated_at"]) for c in companies}
        cls.share_base = {o["company_id"] for o in fx.read_csv(os.path.join(folder, "obligations.csv"))
                          if "2026-04-01" <= o["due_at"][:10] <= "2026-06-30"
                          and o["settled_channel"].upper() in ("BILLPAY", "OUTSIDE")}
        pays = fx.read_csv(os.path.join(folder, "payments.csv"))
        cls.match_base = {p["company_id"] for p in pays if p["status"].upper() == "SETTLED"
                          and "2026-04-01 00:00:00" <= p["created_at"] <= "2026-06-30 23:59:59"}
        in_window = defaultdict(set)   # rule 2 after the live change: two distinct payments
        for p in pays:
            if (p["status"].upper() == "SETTLED"
                    and "2026-05-01 00:00:00" <= p["created_at"] <= "2026-07-05 23:59:59"):
                in_window[p["company_id"]].add(p["payment_id"])
        cls.active_base = {c for c, ids in in_window.items() if len(ids) >= 2}

    @classmethod
    def tearDownClass(cls):
        shutil.rmtree(cls.tmp, True)

    def test_header_is_exactly_the_five_columns(self):
        self.assertEqual(self.header_line, ",".join(COLUMNS))

    def test_one_row_per_company(self):
        self.assertEqual(len(self.rows), len(set(self.company_ids)))
        self.assertEqual(set(self.by_id), set(self.company_ids))

    def test_company_ids_unique(self):
        ids = [r["company_id"] for r in self.rows]
        self.assertEqual(len(ids), len(set(ids)))

    def test_states_are_known(self):
        self.assertLessEqual({r["retention_state"] for r in self.rows}, STATES)

    def test_shares_in_unit_interval_and_formatted(self):
        for r in self.rows:
            for col in ("billpay_share_3m", "not_auto_matched_share_3m"):
                v = r[col]
                if v:
                    self.assertRegex(v, SHARE_RE, (r["company_id"], col))
                    self.assertTrue(Decimal(0) <= Decimal(v) <= Decimal(1))

    def test_contribution_formatted_never_negative_zero(self):
        for r in self.rows:
            self.assertRegex(r["contribution_3m_mxn"], AMOUNT_RE, r["company_id"])
            self.assertNotEqual(r["contribution_3m_mxn"], "-0.00")
            self.assertNotIn(",", r["contribution_3m_mxn"])

    def test_billpay_share_empty_only_without_base(self):
        for r in self.rows:
            has_base = r["company_id"] in self.share_base
            # a base whose total amount is exactly 0 would also be empty; not in these packets
            self.assertEqual(r["billpay_share_3m"] == "", not has_base, r["company_id"])

    def test_not_auto_share_empty_only_without_base(self):
        for r in self.rows:
            self.assertEqual(r["not_auto_matched_share_3m"] == "",
                             r["company_id"] not in self.match_base, r["company_id"])

    def test_immature_iff_activated_on_or_after_cut(self):
        for r in self.rows:
            self.assertEqual(r["retention_state"] == "IMMATURE",
                             self.activated[r["company_id"]] >= CUT, r["company_id"])

    def test_active_iff_mature_with_two_recent_settled_payments(self):
        for r in self.rows:
            cid = r["company_id"]
            expected = self.activated[cid] < CUT and cid in self.active_base
            self.assertEqual(r["retention_state"] == "ACTIVE", expected, cid)



from tests.needs_data import requires_data  # noqa: E402


@requires_data
class TestInvariantsRealData(InvariantsMixin, unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.load(fx.DATA)


class TestInvariantsSynthetic(InvariantsMixin, unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.pkt = tempfile.mkdtemp(prefix="billpay_inv_pkt_")
        t = random_packet(seed=42)
        # zero-amount obligations would make an empty share legitimate; keep the base strict
        for o in t["obligations"]:
            if Decimal(o["amount_mxn"]) == 0:
                o["amount_mxn"] = "1.00"
        fx.write_packet(None, folder=cls.pkt, **t)
        cls.load(cls.pkt)

    @classmethod
    def tearDownClass(cls):
        super().tearDownClass()
        shutil.rmtree(cls.pkt, True)


if __name__ == "__main__":
    unittest.main()
