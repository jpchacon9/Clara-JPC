"""Every key number in docs/memo.md must come from the analysis of data/.

Each entry: the text as it appears in the memo, the metric key in
analysis.json, and how the metric is turned into that text. If the data or the
analysis changes, this test says which sentence of the memo is now wrong.
"""
import os
import unittest

from unittest import mock

from billpay import analysis
from billpay import review as review_module
from billpay.analysis import _build
from billpay.config import DEFAULT
from billpay.io import load_folder
from tests.needs_data import module_requires_data

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
# The memo is sent with the submission, not kept in the repository.
module_requires_data(os.path.join(ROOT, "docs", "memo.md"))

pct1 = lambda v: "%.1f%%" % (v * 100)
pct0 = lambda v: "%d%%" % round(v * 100)
num = lambda v: "%d" % v
mxn_m1 = lambda v: "MXN %.1fM" % (v / 1e6)
k0 = lambda v: "%dk" % round(v / 1000)

CLAIMS = [
    ("454 of 900", "dashboard.inactive_30d", lambda v: "%d of 900" % v),
    ("94 paid since 1 May", "dashboard.inactive_by_state.ACTIVE", lambda v: "%d paid since 1 May" % v),
    ("60 only pay RCV/INFONAVIT", "dashboard.inactive_active_scheduled_only", lambda v: "%d only pay RCV/INFONAVIT" % v),
    ("90 had nothing due", "dashboard.inactive_by_state.NOT_DUE", lambda v: "%d had nothing due" % v),
    ("30 lost their SAT/ERP", "dashboard.inactive_by_state.INSUFFICIENT_DATA", lambda v: "%d lost their SAT/ERP" % v),
    ("240 (26.7%)", "states.lapse_rate_matured", lambda v: "240 (%s)" % pct1(v)),
    ("86.0% to 50.3%", "curves.offer.30d.p5", lambda v: "86.0%% to %.1f%%" % v),
    ("77.7% to 76.0%", "curves.no_offer.30d.p5", lambda v: "77.7%% to %.1f%%" % v),
    ("lapse 45% vs 17.5%", "no_offer.lapse_rate", lambda v: "lapse 45%% vs %s" % pct1(v)),
    ("135 of the 240", "offer.lapsed", lambda v: "%d of the 240" % v),
    ("one-person finance team lapse 67%", "offer.team1.lapse_rate", lambda v: "one-person finance team lapse %s" % pct0(v)),
    ("MXN -603k", "offer.contribution_during_offer_months", lambda v: "MXN -%s" % k0(-v)),
    ("MXN 158M", "offer.free_financed_mxn", lambda v: "MXN %dM" % round(v / 1e6)),
    ("lapse 18.3%", "offer.sep_dec_accountant.lapse_rate", lambda v: "lapse %s" % pct1(v)),
    ("lapse 36.6%", "seg.mid.lapse_rate", lambda v: "lapse %s" % pct1(v)),
    ("7.6% for small", "seg.small.lapse_rate", lambda v: "%s for small" % pct1(v)),
    ("**91%** (n=67)", "mid.first30.single_led.lapse_rate", lambda v: "**%s** (n=67)" % pct0(v)),
    ("**4.5%** (n=110)", "mid.first30.bulk_led.lapse_rate", lambda v: "**%s** (n=110)" % pct1(v)),
    ("lapse 78%, vs 13%", "mid.first90.bulk_unref_ge50.lapse_rate", lambda v: "lapse %s, vs 13%%" % pct0(v)),
    ("**50 minutes per payment**", "sessions.minutes_per_payment", lambda v: "**%d minutes per payment**" % round(v)),
    ("1 of 75", "price.mid.lapsed_last_paid_from_apr2026", lambda v: "%d of 75" % v),
    ("60 left in 2025", "price.mid.lapsed_last_paid_2025", lambda v: "%d left in 2025" % v),
    ("58 of 521", "survey.answered", lambda v: "%d of 521" % v),
    ("MXN 0.3M against MXN 35.5M", "econ.total.financing_fee_revenue", lambda v: "MXN 0.3M against %s" % mxn_m1(v)),
    ("99.2% of revenue", "who.financing_share_of_revenue", lambda v: "%s of revenue" % pct1(v)),
    ("54% of last-12-month", "seg.mid.share_of_contribution_last_12m", lambda v: "%s of last-12-month" % pct0(v)),
    ("(MXN 11.9M)", "seg.mid.contribution_last_12m", lambda v: "(%s)" % mxn_m1(v)),
    ("MXN 8.0k a month", "seg.mid.avg_monthly_contribution_active_now", lambda v: "MXN %.1fk a month" % (v / 1000)),
    ("MXN 5.1M a year", "lost.no_offer.annual", lambda v: "%s a year" % mxn_m1(v)),
    ("mid 3.5M", "lost.mid.annual", lambda v: "mid %.1fM" % (v / 1e6)),
    ("MXN -0.37M", "lost.offer.annual", lambda v: "MXN -%.2fM" % (-v / 1e6)),
    ("MXN 1.96M a year", "at_stake.mid_rising.annual_contribution", lambda v: "MXN %.2fM a year" % (v / 1e6)),
    ("28 active mid", "at_stake.mid_rising.n", lambda v: "%d active mid" % v),
    ("11 of 14", "mid.long_lived_lapsers.rising_not_auto", lambda v: "%d of 14" % v),
    ("25 new mid companies", "mid.immature.single_led_30d", lambda v: "%d new mid companies" % v),
    ("18 of them still paying", "mid.immature.single_led_30d_paid_in_june", lambda v: "%d of them still paying" % v),
    ("90% of the time", "risk.auc_test", lambda v: "%s of the time" % pct0(v)),
    ("(segment alone: 69%)", "risk.auc_segment_baseline", lambda v: "(segment alone: %s)" % pct0(v)),
    ("216 companies it never saw", "risk.n_test", lambda v: "%d companies it never saw" % v),
    ("pays back in month 21", "invest.package.A+F.base.payback_month", lambda v: "pays back in month %d" % v),
    ("| -882k |", "invest.package.A+F.base.net_12m", lambda v: "| -%s |" % k0(-v)),
    ("**+323k**", "invest.package.A+F.base.net_24m", lambda v: "**+%s**" % k0(v)),
    ("**-1.28M**", "invest.package.C.base.net_24m", lambda v: "**-%.2fM**" % (-v / 1e6)),
    ("**+1.21M a year**", "invest.A.base.exit_run_rate", lambda v: "**+%.2fM a year**" % (v / 1e6)),
    ("**-872k**", "invest.C.base.net_12m", lambda v: "**-%s**" % k0(-v)),
    ("**-0.41M a year**", "invest.C.base.exit_run_rate", lambda v: "**-%.2fM a year**" % (-v / 1e6)),
    ("-380k even in its best case", "invest.C.high.net_12m", lambda v: "-%s even in its best case" % k0(-v)),
    ("MXN 1,116k", "derived.A+F.cost", lambda v: "MXN {:,}k".format(round(v / 1000))),
    ("MXN 598k", "invest.C.cost", lambda v: "MXN %s" % k0(v)),
]


class MemoNumbersTest(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        # The memo was written and sent under Annex 1's rule 2 (one settled payment since 1 May).
        # The app now asks for two; the memo's numbers are checked under the rule it was written
        # for. Every review() call made while the memo's analysis builds uses that rule.
        annex_1 = DEFAULT.with_changes(active_min_payments=1)
        analysis._CACHE.clear()
        try:
            with mock.patch.object(review_module.review, "__defaults__", (annex_1,)):
                cls.metrics = _build(load_folder(os.path.join(ROOT, "data")))[0].metrics
        finally:
            analysis._CACHE.clear()
        # The memo prices A and F together: the sum of the two costs in analysis.json.
        cls.metrics["derived.A+F.cost"] = (cls.metrics["invest.A.cost"]["value"]
                                           + cls.metrics["invest.F.cost"]["value"])
        with open(os.path.join(ROOT, "docs", "memo.md"), encoding="utf-8") as f:
            cls.memo = f.read()

    def value(self, key):
        v = self.metrics[key]
        return v["value"] if isinstance(v, dict) else v

    def test_every_claim_is_in_the_memo_and_matches_the_data(self):
        for text, key, render in CLAIMS:
            with self.subTest(claim=text):
                self.assertIn(text, self.memo, "memo no longer says %r" % text)
                self.assertEqual(render(self.value(key)), text,
                                 "%s = %r does not match the memo" % (key, self.value(key)))


if __name__ == "__main__":
    unittest.main()
