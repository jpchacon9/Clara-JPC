"""Company story: unknown ids, the month table and the rule-based summary."""
import json
import unittest

from billpay.company import company_data, render_company
from tests.test_matching import load


def _packet(test):
    companies = [
        {"company_id": "CMP-10100", "activated_at": "2025-09-15 10:00:00",
         "acquisition_channel": "SALES", "offer_code": "FIN0_120",
         "offer_ends_at": "2026-01-13 10:00:00", "employee_band": "11-50"},
        {"company_id": "CMP-10101", "activated_at": "2025-03-01 10:00:00"},
    ]
    payments, allocations, obligations = [], [], []
    for i, day in enumerate(("2025-09-15", "2025-10-10", "2025-11-12", "2025-12-15", "2026-01-05")):
        pid, oid = "PAY-%03d" % i, "OBL-%03d" % i
        amount = "%d.00" % (1000 + i)
        payments.append({"payment_id": pid, "company_id": "CMP-10100",
                         "created_at": day + " 10:00:00", "origin": "INVOICES_MODULE",
                         "funding": "CREDIT_LINE", "provider": "PROV_B", "amount_mxn": amount})
        obligations.append({"obligation_id": oid, "company_id": "CMP-10100", "amount_mxn": amount,
                            "issued_at": "2025-09-01", "due_at": day,
                            "settled_at": day + " 10:00:00", "settled_channel": "BILLPAY",
                            "channel_source": "CLARA_PAYMENT"})
        allocations.append({"payment_id": pid, "obligation_id": oid, "allocated_mxn": amount,
                            "method": "AUTO", "allocated_at": day + " 10:01:00"})
    payments.append({"payment_id": "PAY-REJ", "company_id": "CMP-10100",
                     "created_at": "2025-10-11 10:00:00", "status": "REJECTED",
                     "amount_mxn": "50.00"})
    for i, due in enumerate(("2026-03-10", "2026-04-10", "2026-05-10", "2026-06-10")):
        obligations.append({"obligation_id": "OBL-OUT%d" % i, "company_id": "CMP-10100",
                            "amount_mxn": "%d.00" % (5000 + i), "issued_at": "2026-02-01",
                            "due_at": due, "settled_at": due + " 12:00:00",
                            "settled_channel": "OUTSIDE", "channel_source": "SUPPLIER_RECEIPT"})
    # A second company whose SAT connection expired in Q2.
    payments.append({"payment_id": "PAY-900", "company_id": "CMP-10101",
                     "created_at": "2026-02-10 10:00:00", "amount_mxn": "900.00"})
    coverage = [{"company_id": "CMP-10100"},
                {"company_id": "CMP-10101", "period_start": "2025-03-01",
                 "period_end": "2026-04-15"},
                {"company_id": "CMP-10101", "period_start": "2026-04-16",
                 "period_end": "2026-07-05", "status": "DISCONNECTED", "reason": "AUTH_EXPIRED"}]
    economics = [{"company_id": "CMP-10100", "month": "2025-10", "contribution_mxn": "120.50",
                  "support_contacts": "2"}]
    sessions = [{"company_id": "CMP-10100", "started_at": "2025-12-20 09:00:00",
                 "minutes": "45", "payments_linked": "1"}]
    return load(test, companies=companies, payments=payments, payment_allocations=allocations,
                obligations=obligations, data_coverage=coverage, monthly_economics=economics,
                matching_sessions=sessions)


class CompanyTests(unittest.TestCase):

    def setUp(self):
        self.ds = _packet(self)

    def test_unknown_company_gives_a_clear_message(self):
        text = render_company(self.ds, "CMP-99999")
        self.assertIn("CMP-99999 not found", text)
        self.assertIn("2 companies loaded", text)
        data = company_data(self.ds, "CMP-99999")
        self.assertFalse(data["known"])
        self.assertIn("not found", render_company(self.ds, ""))

    def test_month_table_runs_from_activation_to_june_2026(self):
        data = company_data(self.ds, "cmp-10100")  # ids are case-insensitive
        months = [m["month"] for m in data["months"]]
        self.assertEqual(months[0], "2025-09")
        self.assertEqual(months[-1], "2026-06")
        self.assertEqual(len(months), 10)
        octo = data["months"][1]
        self.assertEqual((octo["settled"], octo["rejected"]), (1, 1))
        self.assertEqual(octo["credit_funded_pct"], 100.0)
        self.assertEqual(octo["contribution_mxn"], 120.5)
        self.assertEqual(octo["support_contacts"], 2)
        dec = data["months"][3]
        self.assertEqual((dec["matching_minutes"], dec["matching_links"]), (45, 1))
        may = data["months"][8]
        self.assertEqual(may["obligations_due"], 1)
        self.assertEqual(may["due_paid_pct"]["OUTSIDE"], 100.0)
        json.dumps(data)

    def test_story_explains_a_lapse_after_the_offer(self):
        data = company_data(self.ds, "CMP-10100")
        self.assertEqual(data["review"]["retention_state"], "LAPSED")
        story = "\n".join(data["story"])
        self.assertIn("entry offer FIN0_120", story)
        self.assertIn("Usage fell after the offer ended on 2026-01-13", story)
        self.assertIn("paid through another channel", story)
        self.assertIn("supplier receipt", story)
        text = render_company(self.ds, "CMP-10100")
        for part in ("What happened", "Month by month", "Data coverage", "rule 5",
                     "Last settled payment: PAY-004"):
            self.assertIn(part, text)

    def test_story_flags_lost_visibility(self):
        data = company_data(self.ds, "CMP-10101")
        self.assertEqual(data["review"]["retention_state"], "INSUFFICIENT_DATA")
        self.assertIn("DISCONNECTED from 2026-04-16", "\n".join(data["story"]))


if __name__ == "__main__":
    unittest.main()
