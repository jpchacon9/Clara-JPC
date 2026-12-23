"""The two-payment rule told honestly: what the QA review of 2026-12-23 found, pinned down.

With ACTIVE needing two settled payments since 1 May, 64 companies that paid once are LAPSED.
They have not stopped paying (53 are bimonthly RCV/INFONAVIT payers), so:
- every count of the first finding adds up, and the exits without them are stated;
- no title contradicts its own number (the offer multiple is computed);
- the churn analyses (friction, price, lost contribution, risk labels) leave them out;
- a company page never says one of them went back to its bank or stopped paying;
- no screen calls the rule in force "Annex 1".
"""
import os
import re
import unittest

from billpay import highlights, risk
from billpay.analysis import _build, _ctx, _findings
from billpay.company import company_data
from billpay.config import DEFAULT
from billpay.i18n import translate
from billpay.io import load_folder
from tests.needs_data import module_requires_data

HERE = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
module_requires_data(os.path.join(HERE, "data", "payments.csv"))
STATIC = os.path.join(HERE, "billpay", "web", "static")


class TwoPaymentRuleStory(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.ds = load_folder(os.path.join(HERE, "data"))
        cls.ctx = _ctx(cls.ds)
        cls.o = _build(cls.ds)[0]
        cls.V = cls.o.v
        cls.findings = _findings(cls.o)

    def test_rule_is_two_payments(self):
        self.assertEqual(DEFAULT.active_min_payments, 2)
        self.assertEqual(self.V("states.lapsed_by_threshold"), 64)
        self.assertEqual(self.V("states.lapsed_by_threshold_scheduled_only"), 53)

    def test_lapsed_split_into_threshold_and_exits(self):
        V = self.V
        self.assertEqual(V("states.lapsed_by_threshold") + V("states.exits"), V("states.LAPSED"))
        self.assertEqual(V("states.exits"), 240)   # the exits are Annex 1's LAPSED
        for c in self.ctx.matured:
            if self.ctx.state(c) == "LAPSED":
                self.assertNotEqual(self.ctx.lapsed_by_threshold(c), self.ctx.exited(c), c)

    def test_first_finding_adds_up(self):
        V = self.V
        inactive = sum(V("dashboard.inactive_by_state.%s" % s)
                       for s in ("ACTIVE", "NOT_DUE", "INSUFFICIENT_DATA", "LAPSED"))
        self.assertEqual(inactive, V("dashboard.inactive_30d"))
        self.assertEqual(V("dashboard.inactive_by_state.LAPSED") + V("dashboard.lapsed_paid_last_30d"),
                         V("states.LAPSED"))
        f = self.findings[0]
        for n in (V("dashboard.inactive_by_state.LAPSED"), V("states.LAPSED"),
                  V("dashboard.lapsed_paid_last_30d"), V("states.exits")):
            self.assertIn(str(n), f["detail"])
        self.assertNotIn("mostly not lost", f["title"])
        es = translate(f["detail"])
        self.assertNotIn("payment", es)            # every sentence has its Spanish rule
        self.assertIn("se fueron 240 (26.7%)", es)

    def test_offer_multiple_matches_its_number(self):
        f = next(x for x in self.findings if x["title"].startswith("Offer companies lapse"))
        a, b = (float(x.rstrip("%")) for x in f["number"].split(" vs "))
        shown = float(re.search(r"lapse ([\d.]+)x", f["title"]).group(1))
        ratio = self.V("offer.lapse_rate") / self.V("no_offer.lapse_rate")
        self.assertAlmostEqual(shown, round(ratio, 1))
        self.assertAlmostEqual(shown, a / b, delta=0.15)
        self.assertIn("%.1fx" % shown, translate(f["title"]))

    def test_risk_labels_leave_out_threshold_lapsed(self):
        known = set(risk.labelled(self.ctx))
        self.assertFalse(any(self.ctx.lapsed_by_threshold(c) for c in known))
        self.assertTrue(all(c in known for c in self.ctx.matured if self.ctx.exited(c)))

    def test_friction_is_monotone_for_small(self):
        fr = highlights._friction(self.ctx, "small")
        vals = [b["value"] for b in fr]
        self.assertEqual(vals, sorted(vals))

    def test_price_counts_exits_only(self):
        # Exits whose last payment is April 2026 or later: the same 1 / 1 / 17 as under Annex 1
        # (with the paid-once companies in, small jumped to 55 and looked like a price effect).
        got = {s: self.V("price.%s.lapsed_last_paid_from_apr2026" % s) for s in ("mid", "small", "offer")}
        self.assertEqual(got, {"mid": 1, "small": 1, "offer": 17})

    def test_alarm_slide_explains_the_gap_between_rate_and_bar(self):
        for seg in ("all", "small"):
            slide = highlights.build(self.ds, seg, "es")["slides"][0]
            self.assertIn("regla de 2 pagos", slide["body"])
            self.assertIn("sin ellas, la pérdida es", slide["body"])
            self.assertNotIn("real", slide["value_note"])

    def test_company_page_never_says_a_paying_company_stopped(self):
        for cid in [c for c in self.ctx.matured if self.ctx.lapsed_by_threshold(c)]:
            story = " ".join(company_data(self.ds, cid)["story"])
            self.assertNotIn("went back to its bank", story, cid)
            self.assertNotIn("Before it stopped", story, cid)
            self.assertNotIn("none was paid with BillPay", story, cid)
            self.assertIn("Lapsed only under the 2-payment rule", story, cid)
            self.assertIn("con el Anexo 1 sería ACTIVE", translate(story.split("State LAPSED. ")[1]), cid)

    def test_ui_does_not_call_the_rule_in_force_annex_1(self):
        with open(os.path.join(STATIC, "app.js"), encoding="utf-8") as f:
            js = f.read()
        self.assertNotIn(">Anexo 1<", js)
        self.assertNotIn("La regla del Anexo 1", js)
        self.assertNotIn("Perdida real", js)
        with open(os.path.join(STATIC, "index.html"), encoding="utf-8") as f:
            html = f.read()
        self.assertIn("ACTIVE exige 2 pagos", html)
        self.assertNotIn("dejó de pagarlo con BillPay", html)   # 64 LAPSED did keep paying
        self.assertIn("Las que pagaron una sola vez no se han ido", html)


if __name__ == "__main__":
    unittest.main()
