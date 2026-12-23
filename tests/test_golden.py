"""Golden numbers on the real packet (data/), verified independently with
tests/reference_review.py before being written here."""
import os
import shutil
import subprocess
import sys
import tempfile
import unittest
from collections import Counter
from decimal import Decimal

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)
sys.path.insert(0, os.path.dirname(HERE))

import fixtures as fx  # noqa: E402

GOLDEN_STATES = {"IMMATURE": 300, "ACTIVE": 469, "INSUFFICIENT_DATA": 30,
                 "NOT_DUE": 97, "LAPSED": 304}  # ACTIVE needs 2 payments (live change)
GOLDEN_CONTRIBUTION = Decimal("7791420.78")
GOLDEN_EMPTY_BILLPAY = 67
GOLDEN_EMPTY_NOT_AUTO = 310


from tests.needs_data import requires_data  # noqa: E402


@requires_data
class TestGolden(unittest.TestCase):
    """Runs the real CLI once, exactly as a reviewer would."""

    @classmethod
    def setUpClass(cls):
        cls.tmp = tempfile.mkdtemp(prefix="billpay_golden_")
        cls.out = os.path.join(cls.tmp, "company_review.csv")
        cls.proc = subprocess.run(
            [sys.executable, "-m", "billpay", "review", "--data", fx.DATA, "--out", cls.out],
            cwd=fx.REPO, stdout=subprocess.PIPE, stderr=subprocess.PIPE,
            universal_newlines=True)
        cls.rows = fx.read_csv(cls.out) if os.path.exists(cls.out) else []

    @classmethod
    def tearDownClass(cls):
        shutil.rmtree(cls.tmp, True)

    def test_cli_exit_code_zero(self):
        self.assertEqual(self.proc.returncode, 0, self.proc.stderr)

    def test_row_count(self):
        self.assertEqual(len(self.rows), 1200)

    def test_state_counts(self):
        self.assertEqual(dict(Counter(r["retention_state"] for r in self.rows)), GOLDEN_STATES)

    def test_contribution_total(self):
        total = sum(Decimal(r["contribution_3m_mxn"]) for r in self.rows)
        self.assertEqual(total, GOLDEN_CONTRIBUTION)

    def test_empty_billpay_share(self):
        self.assertEqual(sum(1 for r in self.rows if r["billpay_share_3m"] == ""),
                         GOLDEN_EMPTY_BILLPAY)

    def test_empty_not_auto_share(self):
        self.assertEqual(sum(1 for r in self.rows if r["not_auto_matched_share_3m"] == ""),
                         GOLDEN_EMPTY_NOT_AUTO)

    def test_cli_equals_in_process(self):
        inproc = fx.run_billpay(fx.DATA)
        self.assertEqual({r["company_id"]: dict(r) for r in self.rows}, inproc)


if __name__ == "__main__":
    unittest.main()
