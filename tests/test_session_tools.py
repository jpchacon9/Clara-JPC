"""Session tools: unseen packet, payment incident desk, live-change rehearsal, bet traffic light."""
import os
import tempfile
import unittest

from billpay import incident, simulator, synth, tripwires, whatif
from billpay.config import DEFAULT
from billpay.io import load_folder
from tests.needs_data import module_requires_data

module_requires_data()

HERE = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
DATA = os.path.join(HERE, "data")
DS = load_folder(DATA)


class SyntheticPacketTests(unittest.TestCase):
    def test_renamed_shuffled_packet_gives_the_same_five_columns(self):
        with tempfile.TemporaryDirectory() as tmp:
            info = synth.build(DATA, tmp, seed=5, keep=0.25)
            raw = open(os.path.join(tmp, "companies.csv"), "rb").read()
            self.assertTrue(raw.startswith(b"\xef\xbb\xbf"))          # BOM
            self.assertIn(b"\r\n", raw)                               # Windows line endings
            self.assertIn(b"note_internal", raw.splitlines()[0])      # unknown column
            ds2 = load_folder(tmp)
            self.assertEqual(ds2.warnings, [])                        # no orphan rows
            self.assertTrue(set(info["company_map"]).isdisjoint(info["company_map"].values()))
            check = synth.check(DS, ds2, info["company_map"])
        self.assertTrue(check["identical"], check["differences"][:3])
        self.assertEqual(check["companies_checked"], 300)

    def test_same_seed_same_packet(self):
        with tempfile.TemporaryDirectory() as a, tempfile.TemporaryDirectory() as b:
            ia = synth.build(DATA, a, seed=9, keep=0.1)
            ib = synth.build(DATA, b, seed=9, keep=0.1)
        self.assertEqual(ia["company_map"], ib["company_map"])


class IncidentTests(unittest.TestCase):
    def test_examples_all_resolve(self):
        ex = incident.examples(DS)
        self.assertEqual(len(ex), 4)
        for q in ex:
            self.assertTrue(incident.lookup(DS, q)["ok"], q)

    def test_rejected_payment(self):
        pid = [q for q in incident.examples(DS) if q.startswith("PAY-")][0]
        r = incident.lookup(DS, pid.lower())                       # case does not matter
        self.assertEqual(r["blast"]["rejected"], 1)
        self.assertIn("rechazados", r["checklist"][0])

    def test_provider_day_counts_add_up(self):
        r = incident.lookup(DS, "PROV_A 2026-06-26", "en")
        b = r["blast"]
        self.assertEqual(b["payments"], b["rejected"] + b["never_linked"] + b["linked_by_hand"]
                         + b["linked_automatically"])
        self.assertTrue(r["checklist"][0].startswith("1 rejected"))

    def test_unknown_input_is_a_clear_error(self):
        self.assertFalse(incident.lookup(DS, "hello")["ok"])
        self.assertFalse(incident.lookup(DS, "PAY-999999")["ok"])


class WhatIfTests(unittest.TestCase):
    def test_moving_active_from_only_demotes_active_companies(self):
        r = whatif.run(DS, {"active_from": "2026-06-01"})
        self.assertGreater(r["n_moved"], 0)
        self.assertEqual({t["from"] for t in r["transitions"]}, {"ACTIVE"})
        self.assertIn("test_config_change::test_moving_active_from_to_june", r["tests"])
        self.assertEqual(DEFAULT.active_from.month, 5)                 # default untouched

    def test_contribution_months_changes_only_that_column(self):
        r = whatif.run(DS, {"contribution_months": "2026-05,2026-06"})
        self.assertEqual(r["n_moved"], 0)
        self.assertEqual(list(r["column_changes"]), ["contribution_3m_mxn"])

    def test_bad_input_is_refused(self):
        for changes in ({"foo": "1"}, {"active_from": "yesterday"}, {"not_due_min_months": "99"}, {}):
            with self.assertRaises(whatif.WhatIfError):
                whatif.run(DS, changes)


class TripwireTests(unittest.TestCase):
    def test_six_signals_with_known_statuses(self):
        r = tripwires.build(DS)
        self.assertEqual(len(r["signals"]), 6)
        for s in r["signals"]:
            self.assertIn(s["status"], ("ok", "watch", "tripped", "baseline", "pending"))
            self.assertTrue(s["triggers_es"] and s["triggers_en"])

    def test_own_funds_did_not_drop_after_april(self):
        s = {x["id"]: x for x in tripwires.build(DS)["signals"]}["own_funds_share"]
        self.assertEqual(s["status"], "ok")
        self.assertGreaterEqual(s["value"], s["baseline"] - 0.025)


class TrajectoryTests(unittest.TestCase):
    def test_payback_month_is_where_the_trajectory_turns_positive(self):
        o = simulator.simulate(DS)["options"]
        af = o["A+F"]
        first = next(p["month"] for p in af["trajectory"] if p["net"] >= 0)
        self.assertEqual(first, af["payback_month"])
        self.assertEqual(af["trajectory"][0]["net"], af["net_12m"])
        self.assertEqual(af["trajectory"][12]["net"], af["net_24m"])
        self.assertTrue(all(p["net"] < 0 for p in o["C"]["trajectory"]))


if __name__ == "__main__":
    unittest.main()
