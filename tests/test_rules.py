"""One test per rule and per edge case of Annex 1, on tiny synthetic packets.

Every case is checked against BOTH billpay.review and the independent
tests/reference_review.py, so a test pins the interpretation, not one
implementation.
"""
import os
import sys
import unittest
from decimal import Decimal

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)
sys.path.insert(0, os.path.dirname(HERE))

import fixtures as fx  # noqa: E402
from fixtures import (allocation, company, coverage, economics, lapsed_base,  # noqa: E402
                      merge, obligation, payment)
from reference_review import reference_review  # noqa: E402

C = "CMP-1"


class RuleCase(unittest.TestCase):
    def results(self, **tables):
        folder = fx.write_packet(self, **tables)
        return fx.run_billpay(folder), reference_review(folder)

    def assertRow(self, tables, cid=C, **expected):
        got, ref = self.results(**tables)
        for name, impl in (("billpay", got), ("reference", ref)):
            self.assertIn(cid, impl, name)
            for col, value in expected.items():
                self.assertEqual(impl[cid][col], value,
                                 "%s %s %s: %r != %r" % (name, cid, col, impl[cid][col], value))
        return got[cid]

    def assertState(self, tables, state, cid=C):
        return self.assertRow(tables, cid, retention_state=state)


class TestImmature(RuleCase):
    def test_activated_exactly_at_cut_is_immature(self):
        t = lapsed_base(C)
        t["companies"] = [company(C, "2026-01-08 00:00:00")]
        self.assertState(t, "IMMATURE")

    def test_activated_one_second_before_cut_is_not_immature(self):
        t = lapsed_base(C)
        t["companies"] = [company(C, "2026-01-07 23:59:59")]
        self.assertState(t, "LAPSED")

    def test_immature_wins_over_active(self):
        t = merge(lapsed_base(C), {"payments": [payment(C, "2026-06-01 10:00:00")]})
        t["companies"] = [company(C, "2026-03-01 09:00:00")]
        self.assertState(t, "IMMATURE")


class TestActive(RuleCase):
    """Rule 2 after the live change: ACTIVE needs at least TWO distinct settled payments in
    the window (Annex 1 asked for one; config.active_min_payments holds the number)."""
    MID = "2026-06-15 10:00:00"

    def case(self, *created, status="SETTLED"):
        return merge(lapsed_base(C), {"payments": [payment(C, t, status) for t in created]})

    def test_two_settled_at_window_start_are_active(self):
        self.assertState(self.case("2026-05-01 00:00:00", self.MID), "ACTIVE")

    def test_two_settled_at_window_end_are_active(self):
        self.assertState(self.case(self.MID, "2026-07-05 23:59:59"), "ACTIVE")

    def test_one_settled_payment_is_no_longer_enough(self):
        t = self.case(self.MID)
        self.assertState(t, "LAPSED")
        from billpay.io import load_folder
        from billpay.review import review
        row = review(load_folder(fx.write_packet(self, **t)))[0]
        self.assertIn("rule 2 not met: only 1 settled payment(s) created 2026-05-01 to "
                      "2026-07-05, 2 needed", row.reasons)

    def test_annex_1_threshold_is_one_config_value_away(self):
        from billpay.config import DEFAULT
        got = fx.run_billpay(fx.write_packet(self, **self.case(self.MID)),
                             DEFAULT.with_changes(active_min_payments=1))
        self.assertEqual(got[C]["retention_state"], "ACTIVE")

    def test_second_payment_one_second_before_window_does_not_count(self):
        self.assertState(self.case("2026-04-30 23:59:59", self.MID), "LAPSED")

    def test_second_payment_after_data_end_does_not_count(self):
        self.assertState(self.case(self.MID, "2026-07-06 00:00:00"), "LAPSED")

    def test_rejected_second_payment_does_not_count(self):
        t = self.case(self.MID)
        t["payments"].append(payment(C, "2026-06-20 10:00:00", "REJECTED"))
        self.assertState(t, "LAPSED")

    def test_same_payment_id_twice_counts_once(self):
        t = self.case(self.MID)
        t["payments"].append(dict(t["payments"][0]))
        self.assertState(t, "LAPSED")

    def test_two_payments_the_same_day_count_as_two(self):
        self.assertState(self.case("2026-06-15 10:00:00", "2026-06-15 10:00:01"), "ACTIVE")

    def test_active_wins_over_insufficient_data(self):
        t = {"companies": [company(C)],
             "payments": [payment(C, self.MID), payment(C, "2026-06-20 10:00:00")]}
        self.assertState(t, "ACTIVE")

    def test_one_payment_falls_through_to_later_rules(self):
        t = {"companies": [company(C)], "payments": [payment(C, self.MID)]}
        self.assertState(t, "INSUFFICIENT_DATA")


class TestInsufficientData(RuleCase):
    def case(self, cov):
        t = lapsed_base(C)
        t["data_coverage"] = cov
        return t

    def test_one_day_gap_is_insufficient(self):
        self.assertState(self.case([coverage(C, "2025-01-01", "2026-05-14"),
                                    coverage(C, "2026-05-16", "2026-07-05")]),
                         "INSUFFICIENT_DATA")

    def test_adjacent_periods_both_ends_included(self):
        self.assertState(self.case([coverage(C, "2025-01-01", "2026-05-15"),
                                    coverage(C, "2026-05-16", "2026-07-05")]), "LAPSED")

    def test_two_sources_together_cover_window(self):
        self.assertState(self.case([
            coverage(C, "2025-01-01", "2026-05-15", source="SAT_SYNC"),
            coverage(C, "2026-05-16", "2026-07-05", source="ERP_SYNC")]), "LAPSED")

    def test_partial_period_does_not_count(self):
        self.assertState(self.case([
            coverage(C, "2025-01-01", "2026-05-15"),
            coverage(C, "2026-05-16", "2026-07-05", status="PARTIAL", reason="X")]),
            "INSUFFICIENT_DATA")

    def test_disconnected_period_does_not_count(self):
        self.assertState(self.case([
            coverage(C, "2025-01-01", "2026-05-15"),
            coverage(C, "2026-05-16", "2026-07-05", status="DISCONNECTED", reason="X")]),
            "INSUFFICIENT_DATA")

    def test_disconnected_source_does_not_cancel_complete_other_source(self):
        self.assertState(self.case([
            coverage(C, "2025-01-01", "2026-07-05", source="ERP_SYNC"),
            coverage(C, "2026-05-01", "2026-05-31", source="SAT_SYNC",
                     status="DISCONNECTED", reason="X")]), "LAPSED")

    def test_no_coverage_rows_is_insufficient(self):
        self.assertState(self.case([]), "INSUFFICIENT_DATA")

    def test_window_exactly_covered(self):
        self.assertState(self.case([coverage(C, "2026-04-01", "2026-06-30")]), "LAPSED")

    def test_first_day_missing(self):
        self.assertState(self.case([coverage(C, "2026-04-02", "2026-07-05")]),
                         "INSUFFICIENT_DATA")

    def test_last_day_missing(self):
        self.assertState(self.case([coverage(C, "2025-01-01", "2026-06-29")]),
                         "INSUFFICIENT_DATA")

    def test_gap_outside_window_is_ignored(self):
        self.assertState(self.case([coverage(C, "2025-01-01", "2026-03-01"),
                                    coverage(C, "2026-03-20", "2026-07-05")]), "LAPSED")


class TestNotDue(RuleCase):
    def case(self, obligations):
        t = lapsed_base(C)
        t["obligations"] = obligations
        return t

    def test_obligations_in_one_month_only(self):
        self.assertState(self.case([obligation(C, "2026-04-01"), obligation(C, "2026-04-30"),
                                    obligation(C, "2026-04-15", channel="BILLPAY")]),
                         "NOT_DUE")

    def test_no_obligations(self):
        self.assertState(self.case([]), "NOT_DUE")

    def test_obligations_in_two_months_is_lapsed(self):
        self.assertState(self.case([obligation(C, "2026-04-30"), obligation(C, "2026-06-01")]),
                         "LAPSED")

    def test_obligations_outside_window_do_not_count(self):
        self.assertState(self.case([obligation(C, "2026-03-31"), obligation(C, "2026-04-15"),
                                    obligation(C, "2026-07-01")]), "NOT_DUE")

    def test_any_type_and_any_settlement_status_counts(self):
        self.assertState(self.case([
            obligation(C, "2026-04-15", channel="UNKNOWN"),
            obligation(C, "2026-05-17", obligation_type="GOV_RCV_INFONAVIT",
                       source="SCHEDULE", due_source="SCHEDULE")]), "LAPSED")


class TestBillpayShare(RuleCase):
    def case(self, obligations):
        t = lapsed_base(C)
        t["obligations"] = obligations
        return t

    def test_unknown_and_empty_channels_excluded(self):
        self.assertRow(self.case([
            obligation(C, "2026-04-10", "300.00", "BILLPAY"),
            obligation(C, "2026-05-10", "100.00", "OUTSIDE"),
            obligation(C, "2026-05-11", "1000.00", "UNKNOWN"),
            obligation(C, "2026-06-11", "500.00", "")]), billpay_share_3m="0.750")

    def test_by_amount_not_count(self):
        self.assertRow(self.case([
            obligation(C, "2026-04-10", "900.00", "BILLPAY"),
            obligation(C, "2026-05-10", "50.00", "OUTSIDE"),
            obligation(C, "2026-05-10", "50.00", "OUTSIDE")]), billpay_share_3m="0.900")

    def test_empty_when_no_qualifying_obligation(self):
        self.assertRow(self.case([obligation(C, "2026-04-10", "300.00", "UNKNOWN"),
                                  obligation(C, "2026-05-10", "300.00", "")]),
                       billpay_share_3m="")

    def test_empty_with_no_obligations(self):
        self.assertRow(self.case([]), billpay_share_3m="")

    def test_due_window_edges(self):
        self.assertRow(self.case([
            obligation(C, "2026-03-31", "1000.00", "OUTSIDE"),
            obligation(C, "2026-04-01", "100.00", "BILLPAY"),
            obligation(C, "2026-06-30", "100.00", "OUTSIDE"),
            obligation(C, "2026-07-01", "1000.00", "OUTSIDE")]), billpay_share_3m="0.500")

    def test_settled_in_july_counts_by_due_date(self):
        self.assertRow(self.case([
            obligation(C, "2026-06-28", "100.00", "BILLPAY", settled_at="2026-07-03 10:00:00"),
            obligation(C, "2026-05-10", "300.00", "OUTSIDE")]), billpay_share_3m="0.250")

    def test_all_outside_is_zero_not_empty(self):
        self.assertRow(self.case([obligation(C, "2026-04-10", "1.00", "OUTSIDE"),
                                  obligation(C, "2026-05-10", "1.00", "OUTSIDE")]),
                       billpay_share_3m="0.000")

    def test_all_billpay_is_one(self):
        self.assertRow(self.case([obligation(C, "2026-04-10", "1.00", "BILLPAY"),
                                  obligation(C, "2026-05-10", "1.00", "BILLPAY")]),
                       billpay_share_3m="1.000")

    def test_rounds_to_three_decimals(self):
        self.assertRow(self.case([obligation(C, "2026-04-10", "200.00", "BILLPAY"),
                                  obligation(C, "2026-05-10", "100.00", "OUTSIDE")]),
                       billpay_share_3m="0.667")

    def test_share_computed_for_every_state(self):
        # IMMATURE companies still get the share
        t = self.case([obligation(C, "2026-04-10", "100.00", "BILLPAY")])
        t["companies"] = [company(C, "2026-02-01 10:00:00")]
        self.assertRow(t, retention_state="IMMATURE", billpay_share_3m="1.000")


class TestNotAutoMatchedShare(RuleCase):
    def test_auto_manual_none_and_july_links(self):
        pays = [payment(C, "2026-04-05 10:00:00", payment_id="P-BOTH"),
                payment(C, "2026-04-06 10:00:00", payment_id="P-MANUAL"),
                payment(C, "2026-04-07 10:00:00", payment_id="P-NONE"),
                payment(C, "2026-06-30 10:00:00", payment_id="P-JULY")]
        allocs = [allocation("P-BOTH", "AUTO"), allocation("P-BOTH", "MANUAL"),
                  allocation("P-MANUAL", "MANUAL"),
                  allocation("P-JULY", "AUTO", allocated_at="2026-07-03 08:00:00")]
        t = merge(lapsed_base(C), {"payments": pays, "payment_allocations": allocs})
        self.assertRow(t, not_auto_matched_share_3m="0.500")

    def test_both_auto_and_manual_counts_as_auto(self):
        t = merge(lapsed_base(C), {
            "payments": [payment(C, "2026-04-05 10:00:00", payment_id="P1")],
            "payment_allocations": [allocation("P1", "MANUAL"), allocation("P1", "AUTO")]})
        self.assertRow(t, not_auto_matched_share_3m="0.000")

    def test_no_allocation_counts_as_not_auto(self):
        t = merge(lapsed_base(C), {"payments": [payment(C, "2026-04-05 10:00:00")]})
        self.assertRow(t, not_auto_matched_share_3m="1.000")

    def test_july_auto_link_still_counts(self):
        t = merge(lapsed_base(C), {
            "payments": [payment(C, "2026-06-30 23:59:59", payment_id="P1")],
            "payment_allocations": [allocation("P1", "AUTO",
                                               allocated_at="2026-07-05 23:00:00")]})
        self.assertRow(t, not_auto_matched_share_3m="0.000")

    def test_window_edges_and_rejected_excluded(self):
        pays = [payment(C, "2026-03-31 23:59:59"),                       # before
                payment(C, "2026-04-01 00:00:00", payment_id="P-IN1"),  # in, auto
                payment(C, "2026-06-30 23:59:59"),                       # in, not auto
                payment(C, "2026-07-01 00:00:00"),                       # after
                payment(C, "2026-05-01 10:00:00", status="REJECTED")]    # rejected
        t = merge(lapsed_base(C), {"payments": pays,
                                   "payment_allocations": [allocation("P-IN1")]})
        self.assertRow(t, not_auto_matched_share_3m="0.500")

    def test_empty_when_only_rejected(self):
        t = merge(lapsed_base(C), {
            "payments": [payment(C, "2026-04-05 10:00:00", status="REJECTED")]})
        self.assertRow(t, not_auto_matched_share_3m="", retention_state="LAPSED")

    def test_empty_when_no_payments(self):
        self.assertRow(lapsed_base(C), not_auto_matched_share_3m="")

    def test_rounds_to_three_decimals(self):
        pays = [payment(C, "2026-04-0%d 10:00:00" % d, payment_id="P%d" % d) for d in (1, 2, 3)]
        t = merge(lapsed_base(C), {"payments": pays,
                                   "payment_allocations": [allocation("P1")]})
        self.assertRow(t, not_auto_matched_share_3m="0.667")


class TestContribution(RuleCase):
    def test_sums_only_april_to_june(self):
        t = merge(lapsed_base(C), {"monthly_economics": [
            economics(C, "2026-03", "1000.00"), economics(C, "2026-04", "10.10"),
            economics(C, "2026-05", "-2.05"), economics(C, "2026-06", "100.00"),
            economics(C, "2026-07", "1000.00"), economics(C, "2025-05", "1000.00")]})
        self.assertRow(t, contribution_3m_mxn="108.05")

    def test_zero_with_no_rows(self):
        self.assertRow(lapsed_base(C), contribution_3m_mxn="0.00")

    def test_never_negative_zero(self):
        t = merge(lapsed_base(C), {"monthly_economics": [
            economics(C, "2026-04", "10.00"), economics(C, "2026-05", "-10.00")]})
        self.assertRow(t, contribution_3m_mxn="0.00")

    def test_tiny_negative_rounds_to_plain_zero(self):
        t = merge(lapsed_base(C), {"monthly_economics": [economics(C, "2026-04", "-0.004")]})
        self.assertRow(t, contribution_3m_mxn="0.00")

    def test_two_decimals_no_thousands_separator(self):
        t = merge(lapsed_base(C), {"monthly_economics": [
            economics(C, "2026-04", "1234567.891"), economics(C, "2026-05", "0.001")]})
        self.assertRow(t, contribution_3m_mxn="1234567.89")

    def test_negative_total(self):
        t = merge(lapsed_base(C), {"monthly_economics": [economics(C, "2026-06", "-1500.5")]})
        self.assertRow(t, contribution_3m_mxn="-1500.50")


class TestRoundingTolerance(RuleCase):
    """Annex 1: reviewers accept +-1 in the last decimal, so a tie may go either way."""

    def test_half_thousandth_tie_within_tolerance(self):
        t = lapsed_base(C)
        t["obligations"] = [obligation(C, "2026-04-10", "1.00", "BILLPAY"),
                            obligation(C, "2026-05-10", "1999.00", "OUTSIDE")]  # 0.0005
        got, ref = self.results(**t)
        for impl in (got, ref):
            self.assertLessEqual(abs(Decimal(impl[C]["billpay_share_3m"]) - Decimal("0.0005")),
                                 Decimal("0.001"))


class TestCompanyScope(RuleCase):
    def test_one_row_per_company_even_if_duplicated(self):
        t = lapsed_base(C)
        t["companies"] = [company(C), company(C, "2026-03-01 00:00:00")]
        got, ref = self.results(**t)
        self.assertEqual(list(got), [C])
        self.assertEqual(got[C]["retention_state"], "LAPSED")  # first row kept
        self.assertEqual(got, ref)

    def test_rows_of_unknown_companies_are_ignored(self):
        t = merge(lapsed_base(C), {
            "payments": [payment("GHOST", "2026-06-01 10:00:00")],
            "monthly_economics": [economics("GHOST", "2026-04", "50.00")],
            "obligations": [obligation("GHOST", "2026-04-10", "1.00", "BILLPAY")]})
        got, ref = self.results(**t)
        self.assertEqual(set(got), {C})
        self.assertEqual(got, ref)

    def test_company_with_no_other_rows(self):
        self.assertRow({"companies": [company(C)]}, retention_state="INSUFFICIENT_DATA",
                       billpay_share_3m="", not_auto_matched_share_3m="",
                       contribution_3m_mxn="0.00")


if __name__ == "__main__":
    unittest.main()
