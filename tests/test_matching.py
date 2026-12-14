"""Match suggester: candidate generation, ranking, the backtest's leakage guard, output."""
import csv
import json
import os
import shutil
import tempfile
import unittest

from billpay.io import FILES, REQUIRED, load_folder
from billpay import matching
from billpay.matching import (BACKTEST, COMBO, EXACT, HIGH, LIVE, PARTIAL, REMAINING,
                              MatchContext, backtest, format_backtest, rank_payment,
                              suggest_all, suggest_for_company, write_suggestions)

# ---------------------------------------------------------------- tiny packet builder

DEFAULTS = {
    "companies": {"activated_at": "2025-06-01 10:00:00", "acquisition_channel": "SALES",
                  "industry": "RETAIL", "state": "JALISCO", "employee_band": "51-250",
                  "finance_team_size": "4", "erp_type": "SPREADSHEET",
                  "has_own_funds_account": "Y", "credit_line_mxn": "500000.00",
                  "analytics_consent": "Y"},
    "obligations": {"obligation_type": "SUPPLIER_INVOICE", "supplier_id": "SUP-1",
                    "source": "SAT_SYNC", "issued_at": "2026-05-01", "due_at": "2026-06-05",
                    "due_source": "TERMS_DEFAULT", "amount_mxn": "100.00"},
    "payments": {"created_at": "2026-06-01 10:00:00", "origin": "BULK_FILE", "batch_id": "",
                 "funding": "OWN_FUNDS", "provider": "PROV_A", "amount_mxn": "100.00",
                 "status": "SETTLED", "fee_mxn": "9.00"},
    "payment_allocations": {"method": "AUTO", "allocated_at": "2026-06-01 10:05:00"},
    "matching_sessions": {"started_at": "2026-06-10 10:00:00", "minutes": "50",
                          "payments_linked": "1"},
    "data_coverage": {"source": "SAT_SYNC", "period_start": "2025-01-01",
                      "period_end": "2026-07-05", "status": "COMPLETE"},
    "monthly_economics": {"settled_payments": "0", "credit_funded_mxn": "0.00",
                          "payment_fee_revenue_mxn": "0.00", "financing_fee_revenue_mxn": "0.00",
                          "cost_of_funds_mxn": "0.00", "provider_cost_mxn": "0.00",
                          "support_contacts": "0", "support_cost_mxn": "0.00",
                          "contribution_mxn": "0.00"},
    "dashboard_snapshot": {},
}


def write_packet(test, **tables):
    """Write the eight CSVs (only the given rows; defaults fill other columns) to a temp dir."""
    folder = tempfile.mkdtemp(prefix="billpay-test-")
    test.addCleanup(shutil.rmtree, folder, True)
    for name, fname in FILES.items():
        cols = REQUIRED[name]
        with open(os.path.join(folder, fname), "w", newline="", encoding="utf-8") as handle:
            w = csv.DictWriter(handle, fieldnames=cols, lineterminator="\n")
            w.writeheader()
            for i, row in enumerate(tables.get(name, [])):
                full = dict(DEFAULTS[name])
                if name == "payment_allocations":
                    full["allocation_id"] = "ALC-%06d" % (i + 1)
                    full.setdefault("allocated_mxn", row.get("allocated_mxn", "100.00"))
                if name == "matching_sessions":
                    full["session_id"] = "MSS-%06d" % (i + 1)
                full.update(row)
                w.writerow({c: full.get(c, "") for c in cols})
    return folder


def load(test, **tables):
    return load_folder(write_packet(test, **tables))


def obl(oid, amount, cid="CMP-10002", **kw):
    return dict(obligation_id=oid, company_id=cid, amount_mxn=amount, **kw)


def pay(pid, amount, cid="CMP-10002", **kw):
    return dict(payment_id=pid, company_id=cid, amount_mxn=amount, **kw)


def alloc(pid, oid, amount, method="AUTO", at="2026-06-01 10:05:00"):
    return dict(payment_id=pid, obligation_id=oid, allocated_mxn=amount, method=method,
                allocated_at=at)


COMPANY = [{"company_id": "CMP-10002"}, {"company_id": "CMP-10003"}]


def top(ds, pid, mode=LIVE):
    ctx = MatchContext(ds)
    return rank_payment(ctx.payment_by_id[pid], ctx, mode=mode)


# ---------------------------------------------------------------- tests

class CandidateTests(unittest.TestCase):

    def test_exact_single_match(self):
        ds = load(self, companies=COMPANY,
                  obligations=[obl("OBL-1", "1234.56", due_at="2026-06-03"),
                               obl("OBL-2", "999.00", due_at="2026-06-03")],
                  payments=[pay("PAY-1", "1234.56")])
        ranked = top(ds, "PAY-1")
        self.assertEqual(ranked[0]["obligation_ids"], ["OBL-1"])
        self.assertEqual(ranked[0]["kind"], EXACT)
        self.assertEqual(ranked[0]["confidence"], HIGH)
        self.assertIn("exact amount", ranked[0]["reason"])
        self.assertIn("due 2 days after payment", ranked[0]["reason"])
        self.assertIn("only candidate", ranked[0]["reason"])

    def test_amount_must_match_to_the_cent(self):
        ds = load(self, companies=COMPANY, obligations=[obl("OBL-1", "1234.57")],
                  payments=[pay("PAY-1", "1234.56")])
        self.assertEqual(top(ds, "PAY-1"), [])

    def test_multi_invoice_combo_needs_one_supplier(self):
        ds = load(self, companies=COMPANY,
                  obligations=[obl("OBL-1", "120.00", supplier_id="SUP-A"),
                               obl("OBL-2", "180.00", supplier_id="SUP-A"),
                               obl("OBL-3", "130.00", supplier_id="SUP-B"),
                               obl("OBL-4", "170.00", supplier_id="SUP-C")],
                  payments=[pay("PAY-1", "300.00")])
        ranked = top(ds, "PAY-1")
        self.assertEqual(len(ranked), 1, ranked)  # SUP-B + SUP-C also sum to 300: not offered
        self.assertEqual(ranked[0]["kind"], COMBO)
        self.assertEqual(ranked[0]["obligation_ids"], ["OBL-1", "OBL-2"])
        self.assertEqual(ranked[0]["supplier_id"], "SUP-A")

    def test_three_invoice_combo(self):
        ds = load(self, companies=COMPANY,
                  obligations=[obl("OBL-1", "100.00"), obl("OBL-2", "200.00"),
                               obl("OBL-3", "400.00")],
                  payments=[pay("PAY-1", "700.00")])
        ranked = top(ds, "PAY-1")
        self.assertEqual(ranked[0]["obligation_ids"], ["OBL-1", "OBL-2", "OBL-3"])

    def test_partial_payment_of_larger_invoice(self):
        ds = load(self, companies=COMPANY, obligations=[obl("OBL-1", "34893.55")],
                  payments=[pay("PAY-1", "20936.13")])  # 60%, rounded to the cent
        ranked = top(ds, "PAY-1")
        self.assertEqual(ranked[0]["kind"], PARTIAL)
        self.assertIn("60%", ranked[0]["reason"])

    def test_remaining_balance_after_earlier_payment(self):
        ds = load(self, companies=COMPANY, obligations=[obl("OBL-1", "1000.00")],
                  payments=[pay("PAY-0", "600.00", created_at="2026-05-20 10:00:00"),
                            pay("PAY-1", "400.00")],
                  payment_allocations=[alloc("PAY-0", "OBL-1", "600.00",
                                             at="2026-05-20 10:01:00")])
        ranked = top(ds, "PAY-1")
        self.assertEqual(ranked[0]["kind"], REMAINING)
        self.assertEqual(ranked[0]["obligation_ids"], ["OBL-1"])

    def test_no_candidate(self):
        ds = load(self, companies=COMPANY, obligations=[obl("OBL-1", "500.00")],
                  payments=[pay("PAY-1", "777.77")])
        rows = suggest_all(ds)
        self.assertEqual(len(rows), 1)
        self.assertIsNone(rows[0]["rank"])
        self.assertTrue(rows[0]["reason"].startswith("no candidate"))
        self.assertEqual(rows[0]["link_status"], "UNLINKED")

    def test_obligation_issued_after_payment_is_not_a_candidate(self):
        ds = load(self, companies=COMPANY,
                  obligations=[obl("OBL-1", "500.00", issued_at="2026-06-02")],
                  payments=[pay("PAY-1", "500.00")])
        self.assertEqual(top(ds, "PAY-1"), [])

    def test_obligation_already_paid_by_another_payment_is_skipped(self):
        ds = load(self, companies=COMPANY, obligations=[obl("OBL-1", "500.00")],
                  payments=[pay("PAY-0", "500.00", created_at="2026-05-30 10:00:00"),
                            pay("PAY-1", "500.00")],
                  payment_allocations=[alloc("PAY-0", "OBL-1", "500.00")])
        self.assertEqual(top(ds, "PAY-1"), [])

    def test_other_company_obligations_are_ignored(self):
        ds = load(self, companies=COMPANY, obligations=[obl("OBL-1", "500.00", cid="CMP-10003")],
                  payments=[pay("PAY-1", "500.00")])
        self.assertEqual(top(ds, "PAY-1"), [])

    def test_due_date_breaks_ties(self):
        ds = load(self, companies=COMPANY,
                  obligations=[obl("OBL-1", "500.00", due_at="2026-06-28"),
                               obl("OBL-2", "500.00", due_at="2026-06-03")],
                  payments=[pay("PAY-1", "500.00")])
        ranked = top(ds, "PAY-1")
        self.assertEqual(ranked[0]["obligation_ids"], ["OBL-2"])
        self.assertIn("1 of 2 candidates", ranked[0]["reason"])

    def test_live_mode_penalises_obligation_paid_outside(self):
        ds = load(self, companies=COMPANY,
                  obligations=[obl("OBL-1", "500.00", settled_at="2026-05-25 10:00:00",
                                   settled_channel="OUTSIDE", channel_source="ERP_SYNC")],
                  payments=[pay("PAY-1", "500.00")])
        ranked = top(ds, "PAY-1")
        self.assertIn("already marked paid outside BillPay", ranked[0]["reason"])
        self.assertNotEqual(ranked[0]["confidence"], HIGH)

    def test_auto_linked_payments_are_not_suggested(self):
        ds = load(self, companies=COMPANY, obligations=[obl("OBL-1", "500.00")],
                  payments=[pay("PAY-1", "500.00"), pay("PAY-2", "500.00", status="REJECTED")],
                  payment_allocations=[alloc("PAY-1", "OBL-1", "500.00")])
        self.assertEqual(suggest_all(ds), [])


def _leak_packet(target_settled):
    """PAY-1 was linked by hand to OBL-B (60%). OBL-A (40% of a bigger invoice) is an
    equally good candidate on everything known at creation; only the settlement
    columns that the manual link wrote point to OBL-B."""
    settled = dict(settled_at="2026-06-01 10:00:00", settled_channel="BILLPAY",
                   channel_source="CLARA_PAYMENT") if target_settled else {}
    return dict(
        companies=COMPANY,
        obligations=[obl("OBL-A", "1500.00", supplier_id="SUP-A"),
                     obl("OBL-B", "1000.00", supplier_id="SUP-B", **settled)],
        payments=[pay("PAY-1", "600.00")],
        payment_allocations=[alloc("PAY-1", "OBL-B", "600.00", method="MANUAL",
                                   at="2026-06-20 12:00:00")],
    )


class BacktestTests(unittest.TestCase):

    def test_leakage_guard_settlement_columns_are_not_used(self):
        with_leak = backtest(load(self, **_leak_packet(True)), tune=False)
        without = backtest(load(self, **_leak_packet(False)), tune=False)
        for key in ("precision_at_1", "recall_at_3", "coverage", "top1_contains_true"):
            self.assertEqual(with_leak[key], without[key], key)
        # The tie is broken by id (OBL-A first), not by the leaked settlement.
        self.assertEqual(with_leak["precision_at_1"], 0.0)
        self.assertEqual(with_leak["recall_at_3"], 1.0)

    def test_leakage_guard_own_link_is_hidden_not_counted_as_paid(self):
        ds = load(self, companies=COMPANY,
                  obligations=[obl("OBL-1", "500.00", settled_at="2026-06-01 10:00:00",
                                   settled_channel="BILLPAY", channel_source="CLARA_PAYMENT")],
                  payments=[pay("PAY-1", "500.00")],
                  payment_allocations=[alloc("PAY-1", "OBL-1", "500.00", method="MANUAL",
                                             at="2026-06-15 09:00:00")])
        result = backtest(ds, tune=False)
        self.assertEqual(result["n_payments"], 1)
        self.assertEqual(result["precision_at_1"], 1.0)

    def test_backtest_ignores_links_made_after_the_payment(self):
        # PAY-0 (600) was linked to OBL-1 by hand on 12 June, after PAY-1 (400) was created.
        # Live, PAY-1 pays the remaining balance; replayed at creation, OBL-1 was still whole.
        ds = load(self, companies=COMPANY,
                  obligations=[obl("OBL-1", "1000.00")],
                  payments=[pay("PAY-0", "600.00", created_at="2026-05-30 10:00:00"),
                            pay("PAY-1", "400.00")],
                  payment_allocations=[
                      alloc("PAY-0", "OBL-1", "600.00", method="MANUAL", at="2026-06-12 09:00:00"),
                      alloc("PAY-1", "OBL-1", "400.00", method="MANUAL", at="2026-06-10 09:00:00")])
        ctx = MatchContext(ds)
        replay = rank_payment(ctx.payment_by_id["PAY-1"], ctx, mode=BACKTEST)
        live = rank_payment(ctx.payment_by_id["PAY-1"], ctx, mode=LIVE)
        self.assertEqual(replay[0]["kind"], PARTIAL)
        self.assertEqual(live[0]["kind"], REMAINING)

    def test_metrics_and_report(self):
        ds = load(self, companies=COMPANY,
                  obligations=[obl("OBL-1", "500.00"), obl("OBL-2", "120.00", supplier_id="SUP-X"),
                               obl("OBL-3", "180.00", supplier_id="SUP-X"),
                               obl("OBL-4", "900.00", cid="CMP-10003")],
                  payments=[pay("PAY-1", "500.00"), pay("PAY-2", "300.00", origin="SINGLE",
                                                        provider="PROV_B"),
                            pay("PAY-3", "901.00", cid="CMP-10003")],
                  payment_allocations=[
                      alloc("PAY-1", "OBL-1", "500.00", method="MANUAL", at="2026-06-09 10:00:00"),
                      alloc("PAY-2", "OBL-2", "120.00", method="MANUAL", at="2026-06-09 10:00:00"),
                      alloc("PAY-2", "OBL-3", "180.00", method="MANUAL", at="2026-06-09 10:00:00"),
                      alloc("PAY-3", "OBL-4", "900.00", method="MANUAL", at="2026-06-09 10:00:00")],
                  matching_sessions=[{"company_id": "CMP-10002", "minutes": "90",
                                      "payments_linked": "3"}])
        r = backtest(ds)
        self.assertEqual(r["n_payments"], 3)
        self.assertAlmostEqual(r["precision_at_1"], 2 / 3)
        self.assertAlmostEqual(r["coverage"], 2 / 3)
        self.assertAlmostEqual(r["recall_at_3"], 2 / 3)
        self.assertEqual(r["holdout"]["tune_even_ids"]["n_payments"], 2)
        self.assertEqual(r["holdout"]["report_odd_ids"]["n_payments"], 1)
        self.assertEqual(r["by_kind"]["MULTI_INVOICE"]["precision_at_1"], 1.0)
        self.assertIn("BULK_FILE", r["by_origin"])
        self.assertIn("PROV_B", r["by_provider"])
        self.assertAlmostEqual(r["minutes_per_link"], 30.0)
        self.assertAlmostEqual(r["minutes_saved_total"], 60.0)
        text = format_backtest(r)
        self.assertIn("P@1", text)
        self.assertIn("holdout", text)


class OutputTests(unittest.TestCase):

    def test_write_suggestions_creates_folder_and_neutralises_text(self):
        folder = tempfile.mkdtemp()
        self.addCleanup(shutil.rmtree, folder, True)
        path = os.path.join(folder, "sub", "s.csv")
        row = {"payment_id": "=HYPERLINK(1)", "company_id": "+C", "reason": "@x",
               "payment_amount": -5.0, "rank": 1, "score": 95}
        write_suggestions([row], path)
        with open(path, newline="", encoding="utf-8") as handle:
            out = list(csv.DictReader(handle))[0]
        self.assertEqual(out["payment_id"], "'=HYPERLINK(1)")
        self.assertEqual(out["company_id"], "'+C")
        self.assertEqual(out["reason"], "'@x")
        self.assertEqual(out["payment_amount"], "-5.00")

    def test_suggest_for_company_is_json_serialisable(self):
        ds = load(self, companies=COMPANY, obligations=[obl("OBL-1", "500.00")],
                  payments=[pay("PAY-1", "500.00")])
        data = suggest_for_company(ds, "CMP-10002")
        json.dumps(data)
        self.assertEqual(data["summary"]["unlinked_with_high"], 1)
        self.assertEqual(data["payments"][0]["suggestions"][0]["obligation_ids"], "OBL-1")

    def test_context_is_cached_per_dataset(self):
        ds = load(self, companies=COMPANY)
        self.assertIs(matching.get_context(ds), matching.get_context(ds))


if __name__ == "__main__":
    unittest.main()
