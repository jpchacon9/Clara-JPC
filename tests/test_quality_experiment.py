"""Quality reporting and the honest, balanced retention sample plan."""
import unittest

from billpay.experiment import retention_plan
from billpay.quality import report
from tests.test_matching import load


class QualityTests(unittest.TestCase):
    def test_report_counts_rows_and_coverage_without_hiding_missing_companies(self):
        ds = load(self,
                  companies=[{"company_id": "CMP-10001"}, {"company_id": "CMP-10002"}],
                  data_coverage=[{"company_id": "CMP-10001", "status": "COMPLETE",
                                  "source": "SAT_SYNC"}])
        result = report(ds)
        self.assertEqual(result["company_count"], 2)
        self.assertEqual(result["coverage"]["without_records"], 1)
        self.assertEqual(result["coverage"]["complete"], 1)
        self.assertEqual(result["tables"][0], {"name": "companies", "rows": 2})


class ExperimentTests(unittest.TestCase):
    def setUp(self):
        companies = [{"company_id": "CMP-10001", "activated_at": "2026-05-01 10:00:00"},
                     {"company_id": "CMP-10002", "activated_at": "2026-05-02 10:00:00"}]
        payments = []
        for i, cid in enumerate(("CMP-10001", "CMP-10002")):
            payments.extend([
                {"company_id": cid, "payment_id": "PAY-%s-A" % i,
                 "created_at": "2026-05-%02d 11:00:00" % (3 + i), "origin": "SINGLE"},
                {"company_id": cid, "payment_id": "PAY-%s-B" % i,
                 "created_at": "2026-06-%02d 11:00:00" % (10 + i), "origin": "SINGLE"},
            ])
        self.ds = load(self, companies=companies, payments=payments)

    def test_plan_is_reproducible_balanced_and_explicitly_historical(self):
        first = retention_plan(self.ds, "seed-a")
        self.assertEqual(first, retention_plan(self.ds, "seed-a"))
        self.assertEqual(first["eligible_count"], 2)
        self.assertEqual(first["treatment_count"], 1)
        self.assertEqual(first["control_count"], 1)
        self.assertTrue(first["historical"])
        self.assertIn("does not measure", first["warning"])

    def test_other_seed_still_produces_a_balanced_plan(self):
        a = retention_plan(self.ds, "seed-a")
        b = retention_plan(self.ds, "seed-b")
        self.assertEqual(a["eligible_count"], b["eligible_count"])
        self.assertLessEqual(b["difference"], 1)


if __name__ == "__main__":
    unittest.main()
