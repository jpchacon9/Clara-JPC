"""Early-warning model, decision simulator and close alerts."""
import os
import unittest
from datetime import date, timedelta

from billpay import alerts, risk, simulator
from billpay.analysis import _ctx, decision_snapshot
from billpay.io import load_folder
from tests.needs_data import module_requires_data

module_requires_data()

HERE = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
DS = load_folder(os.path.join(HERE, "data"))


class RiskModelTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.r = risk.build(DS)
        cls.ctx = _ctx(DS)

    def test_beats_the_segment_baseline_on_unseen_companies(self):
        m = self.r["model"]
        # Companies LAPSED only by the two-payment rule (they paid since 1 May) stay out of the
        # labels; with them in, the model learnt the bimonthly payers and fell to 0.845.
        self.assertGreaterEqual(m["auc_test"], 0.85)
        self.assertGreater(m["auc_test"], m["auc_segment_baseline"] + 0.1)
        self.assertLess(m["brier_test"], m["brier_base_rate"])

    def test_train_and_test_do_not_overlap_and_are_stable(self):
        known = risk.labelled(self.ctx)
        train = {c for c in known if risk._in_train(c)}
        test = set(known) - train
        self.assertEqual(len(train), self.r["model"]["n_train"])
        self.assertEqual(len(test), self.r["model"]["n_test"])
        self.assertTrue(train and test and not (train & test))

    def test_only_known_outcomes_are_labels(self):
        states = {self.ctx.state(c) for c in risk.labelled(self.ctx)}
        self.assertEqual(states, {"ACTIVE", "LAPSED"})

    def test_features_ignore_everything_after_day_30(self):
        # Hide every payment after day 30: the features must not move.
        cid = "CMP-10088"
        before = risk.features(self.ctx, cid)
        saved = self.ctx.settled[cid]
        try:
            cut = self.ctx.act(cid) + timedelta(days=risk.WINDOW_DAYS)
            self.ctx.settled[cid] = [p for p in saved if p["created_at"] < cut]
            self.assertEqual(before, risk.features(self.ctx, cid))
        finally:
            self.ctx.settled[cid] = saved

    def test_scores_are_probabilities_with_readable_drivers(self):
        for s in self.r["scores"].values():
            self.assertTrue(0.0 <= s["probability"] <= 1.0)
            self.assertLessEqual(len(s["drivers"]), 3)
            for d in s["drivers"]:
                self.assertGreater(d["push"], 0)
                self.assertTrue(d["label"]["es"] and d["label"]["en"])

    def test_driver_label_follows_the_side_of_the_value(self):
        # own funds lowers risk; when it shows as a driver it must say "little".
        w = {c["feature"]: c["weight"] for c in self.r["model"]["coefficients"]}
        self.assertLess(w["own_funds_share_30d"], 0)
        for s in self.r["scores"].values():
            for d in s["drivers"]:
                if d["feature"] == "own_funds_share_30d":
                    self.assertIn("poco", d["label"]["es"])

    def test_companies_under_30_days_are_not_scored(self):
        from billpay.config import DEFAULT
        for cid, s in self.r["scores"].items():
            self.assertGreaterEqual((DEFAULT.data_end - self.ctx.act(cid)).days, risk.WINDOW_DAYS)

    def test_auc_helper(self):
        self.assertEqual(risk.auc([0.1, 0.9], [0, 1]), 1.0)
        self.assertEqual(risk.auc([0.9, 0.1], [0, 1]), 0.0)
        self.assertEqual(risk.auc([0.5, 0.5], [0, 1]), 0.5)

    def test_review_columns_untouched(self):
        from billpay.review import review
        rows = {r.company_id: r.retention_state for r in review(DS)}
        for cid, s in self.r["scores"].items():
            self.assertEqual(s["state"], rows[cid])


class SimulatorTests(unittest.TestCase):
    def test_defaults_reproduce_the_memo(self):
        r = simulator.simulate(DS)
        snap = decision_snapshot(DS)["financial"]["options"]
        for k in ("A+F", "C"):
            self.assertEqual(r["options"][k]["net_12m"], snap[k]["net_12m"])
            self.assertEqual(r["options"][k]["net_24m"], snap[k]["net_24m"])

    def test_more_lapse_cut_means_more_for_A_only(self):
        lo = simulator.simulate(DS, {"a_lapse_cut": 0.04})
        hi = simulator.simulate(DS, {"a_lapse_cut": 0.15})
        self.assertGreater(hi["options"]["A+F"]["net_24m"], lo["options"]["A+F"]["net_24m"])
        self.assertEqual(hi["options"]["C"], lo["options"]["C"])

    def test_cannibalisation_hurts_collections(self):
        none = simulator.simulate(DS, {"c_cannibal": 0})
        full = simulator.simulate(DS, {"c_cannibal": 1})
        self.assertGreater(none["options"]["C"]["net_12m"], full["options"]["C"]["net_12m"])

    def test_levers_are_clamped_and_junk_ignored(self):
        r = simulator.simulate(DS, {"a_lapse_cut": "9", "c_fee": "-1", "a_ship_month": "x", "evil": "1"})
        self.assertEqual(r["levers"]["a_lapse_cut"], 0.40)
        self.assertEqual(r["levers"]["c_fee"], 0.0)
        self.assertEqual(r["levers"]["a_ship_month"], 3)
        self.assertNotIn("evil", r["levers"])

    def test_cost_uses_28k_per_engineering_week(self):
        a = simulator.simulate(DS, {"a_eng_weeks": 24})["options"]["A+F"]["cost"]
        b = simulator.simulate(DS, {"a_eng_weeks": 25})["options"]["A+F"]["cost"]
        self.assertEqual(b - a, 28000)


class AlertTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.r = alerts.build(DS)

    def test_close_and_due_dates(self):
        self.assertEqual(self.r["close"], "2026-07-31")
        self.assertEqual(self.r["due"], "2026-07-24")   # five business days before
        self.assertEqual(alerts.next_close(date(2026, 12, 3)), date(2026, 12, 31))

    def test_ranked_by_money_at_stake(self):
        stakes = [a["stake_mxn_month"] for a in self.r["alerts"]]
        self.assertEqual(stakes, sorted(stakes, reverse=True))
        self.assertEqual([a["rank"] for a in self.r["alerts"]], list(range(1, len(stakes) + 1)))

    def test_early_risk_only_for_new_high_risk_companies(self):
        ctx = _ctx(DS)
        for a in self.r["alerts"]:
            if a["kind"] == "EARLY_RISK":
                self.assertEqual(ctx.state(a["company_id"]), "IMMATURE")
                self.assertGreaterEqual(a["probability"], alerts.HIGH)
            else:
                self.assertEqual(ctx.state(a["company_id"]), "ACTIVE")

    def test_digest_in_both_languages(self):
        es = alerts.digest(self.r, "es", 3)
        en = alerts.digest(self.r, "en", 3)
        self.assertIn("Alertas antes del cierre del 2026-07-31", es)
        self.assertIn("Acción:", es)
        self.assertNotIn("Move to the UUID", es)
        self.assertIn("Alerts before the 2026-07-31 close", en)


if __name__ == "__main__":
    unittest.main()
