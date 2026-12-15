"""The tool must run with one command on a folder it has not seen (Annex 1).

Variants of data/ that a different export of the same files could bring must give
the same five columns; a broken folder must fail with exit code 2 and a clear
"error: ..." line, never a traceback or a silent partial result.
"""
import csv
import os
import shutil
import subprocess
import sys
import tempfile
import unittest

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)
sys.path.insert(0, os.path.dirname(HERE))

import fixtures as fx  # noqa: E402
from reference_review import reference_review  # noqa: E402

CODE_COLUMNS = {"status", "method", "settled_channel", "origin", "funding", "provider",
                "source", "obligation_type"}
DATETIME_COLUMNS = {"created_at", "activated_at", "allocated_at", "settled_at"}
ID_COLUMNS = {"company_id"}


def rewrite_folder(src, dst, bom=False, crlf=False, extra=False, reverse=False, lower=False,
                   iso_t=False, pad=False, rename=None, keep=None):
    """Copy every CSV of `src` to `dst`, changing only its form (or ids, if asked)."""
    for fname in sorted(os.listdir(src)):
        if not fname.endswith(".csv"):
            continue
        with open(os.path.join(src, fname), newline="", encoding="utf-8-sig") as fh:
            reader = csv.reader(fh)
            header = next(reader)
            rows = list(reader)
        out_rows = []
        for raw in rows:
            row = dict(zip(header, raw))
            if keep is not None and fname == "companies.csv" and row["company_id"] not in keep:
                continue
            for col, val in row.items():
                if rename and col in ID_COLUMNS and val in rename:
                    val = rename[val]
                if lower and col in CODE_COLUMNS:
                    val = val.lower()
                if iso_t and col in DATETIME_COLUMNS and len(val) == 19:
                    val = val[:10] + "T" + val[11:]
                if pad and val:
                    val = "  " + val + " "
                row[col] = val
            if extra:
                row["note, free text"] = 'He said "hola", then left'
                row["zz_extra"] = "123"
            out_rows.append(row)
        out_header = list(header)
        if extra:
            out_header = ["note, free text"] + out_header + ["zz_extra"]
        if reverse:
            out_header = list(reversed(out_header))
        if pad:
            out_header = [" %s " % h for h in out_header]
            out_rows = [{" %s " % k: v for k, v in r.items()} for r in out_rows]
        fx.write_csv(os.path.join(dst, fname), out_header, out_rows, bom=bom, crlf=crlf)


def run_cli(folder, out):
    return subprocess.run([sys.executable, "-m", "billpay", "review", "--data", folder,
                           "--out", out], cwd=fx.REPO, stdout=subprocess.PIPE,
                          stderr=subprocess.PIPE, universal_newlines=True)


class TempMixin:
    def tmpdir(self):
        d = tempfile.mkdtemp(prefix="billpay_rob_")
        self.addCleanup(shutil.rmtree, d, True)
        return d

    def cli_rows(self, folder):
        out = os.path.join(self.tmpdir(), "company_review.csv")
        proc = run_cli(folder, out)
        self.assertEqual(proc.returncode, 0, proc.stderr)
        return {r["company_id"]: dict(r) for r in fx.read_csv(out)}, proc



from tests.needs_data import requires_data  # noqa: E402


@requires_data
class TestUnseenFolderVariants(TempMixin, unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.baseline = fx.run_billpay(fx.DATA)

    def variant(self, **kw):
        d = self.tmpdir()
        rewrite_folder(fx.DATA, d, **kw)
        return d

    def test_everything_at_once_through_cli(self):
        d = self.variant(bom=True, crlf=True, extra=True, reverse=True, lower=True,
                         iso_t=True, pad=True)
        got, _ = self.cli_rows(d)
        self.assertEqual(got, self.baseline)
        self.assertEqual(reference_review(d), self.baseline)

    def test_utf8_bom_and_crlf(self):
        self.assertEqual(fx.run_billpay(self.variant(bom=True, crlf=True)), self.baseline)

    def test_extra_and_reordered_columns(self):
        self.assertEqual(fx.run_billpay(self.variant(extra=True, reverse=True)), self.baseline)

    def test_lower_case_codes(self):
        self.assertEqual(fx.run_billpay(self.variant(lower=True)), self.baseline)

    def test_subset_with_renamed_ids(self):
        ids = sorted(self.baseline)
        keep = set(ids[::7])
        rename = {cid: "ACME_" + cid[::-1] for cid in ids}
        d = self.variant(rename=rename, keep=keep)  # keep: original ids
        got, proc = self.cli_rows(d)
        expected = {}
        for cid in keep:
            row = dict(self.baseline[cid])
            row["company_id"] = rename[cid]
            expected[rename[cid]] = row
        self.assertEqual(got, expected)
        # rows of dropped companies stay in the other files: reported, not fatal
        self.assertIn("warning:", proc.stderr)


class TestHeaderOnlyAndSmallFolders(TempMixin, unittest.TestCase):
    def test_all_files_header_only(self):
        d = fx.write_packet(self)
        out = os.path.join(self.tmpdir(), "r.csv")
        proc = run_cli(d, out)
        self.assertEqual(proc.returncode, 0, proc.stderr)
        with open(out, encoding="utf-8") as fh:
            self.assertEqual(fh.read().strip(), ",".join(
                ["company_id", "retention_state", "billpay_share_3m",
                 "not_auto_matched_share_3m", "contribution_3m_mxn"]))

    def test_companies_only_other_files_header_only(self):
        d = fx.write_packet(self, companies=[fx.company("X1"),
                                             fx.company("X2", "2026-02-01 00:00:00")])
        got, _ = self.cli_rows(d)
        self.assertEqual(got, {
            "X1": {"company_id": "X1", "retention_state": "INSUFFICIENT_DATA",
                   "billpay_share_3m": "", "not_auto_matched_share_3m": "",
                   "contribution_3m_mxn": "0.00"},
            "X2": {"company_id": "X2", "retention_state": "IMMATURE",
                   "billpay_share_3m": "", "not_auto_matched_share_3m": "",
                   "contribution_3m_mxn": "0.00"}})
        self.assertEqual(got, reference_review(d))

    def test_upper_case_file_names(self):
        d = fx.write_packet(self, **fx.lapsed_base("X1"))
        for f in os.listdir(d):
            os.rename(os.path.join(d, f), os.path.join(d, f.upper()))
        got, _ = self.cli_rows(d)
        self.assertEqual(got["X1"]["retention_state"], "LAPSED")

    def test_unparseable_value_is_a_warning_not_a_crash(self):
        t = fx.lapsed_base("X1")
        t["monthly_economics"] = [fx.economics("X1", "2026-04", "abc"),
                                  fx.economics("X1", "2026-05", "5.00")]
        got, proc = self.cli_rows(fx.write_packet(self, **t))
        self.assertIn("warning:", proc.stderr)
        self.assertEqual(got["X1"]["contribution_3m_mxn"], "5.00")


class TestBrokenFolders(TempMixin, unittest.TestCase):
    def assertCleanError(self, folder, *needles):
        proc = run_cli(folder, os.path.join(self.tmpdir(), "r.csv"))
        self.assertEqual(proc.returncode, 2, proc.stderr)
        self.assertTrue(proc.stderr.startswith("error: "), proc.stderr)
        self.assertNotIn("Traceback", proc.stderr)
        for n in needles:
            self.assertIn(n, proc.stderr)
        return proc

    def test_missing_file(self):
        d = fx.write_packet(self, skip_files=("payments.csv",), **fx.lapsed_base("X1"))
        self.assertCleanError(d, "payments.csv")

    def test_missing_column(self):
        d = fx.write_packet(self, drop_columns={"obligations.csv": ("due_at",)},
                            **fx.lapsed_base("X1"))
        self.assertCleanError(d, "obligations.csv", "due_at")

    @requires_data
    def test_missing_column_in_real_data_copy(self):
        d = self.tmpdir()
        rewrite_folder(fx.DATA, d)
        path = os.path.join(d, "payment_allocations.csv")
        rows = fx.read_csv(path)
        header = [h for h in rows[0] if h != "method"]
        fx.write_csv(path, header, rows[:10])
        self.assertCleanError(d, "payment_allocations.csv", "method")

    def test_empty_file_without_header(self):
        d = fx.write_packet(self, **fx.lapsed_base("X1"))
        open(os.path.join(d, "data_coverage.csv"), "w").close()
        self.assertCleanError(d, "data_coverage.csv")

    def test_missing_folder(self):
        self.assertCleanError(os.path.join(self.tmpdir(), "nope"), "nope")


if __name__ == "__main__":
    unittest.main()
