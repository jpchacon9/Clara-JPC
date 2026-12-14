"""Build small synthetic packets (the eight CSV files) in a temp folder.

Each test describes only the rows it cares about; every other column gets a
harmless default. Headers are the ones of the real packet (Annex 1), written
here independently of billpay.io so that a test notices if the loader starts
demanding something the packet does not have.

    folder = write_packet(self, companies=[company("C1")], payments=[payment("C1", ...)])
    rows = run_billpay(folder)            # {company_id: {column: str}}
"""
import csv
import os
import shutil
import tempfile

REPO = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
DATA = os.path.join(REPO, "data")

HEADERS = {
    "companies.csv": ["company_id", "activated_at", "acquisition_channel", "offer_code",
                      "offer_ends_at", "industry", "state", "employee_band",
                      "finance_team_size", "erp_type", "has_own_funds_account",
                      "credit_line_mxn", "analytics_consent"],
    "obligations.csv": ["obligation_id", "company_id", "obligation_type", "supplier_id",
                        "source", "issued_at", "due_at", "due_source", "amount_mxn",
                        "settled_at", "settled_channel", "channel_source"],
    "payments.csv": ["payment_id", "company_id", "created_at", "origin", "batch_id",
                     "funding", "provider", "amount_mxn", "status", "fee_mxn"],
    "payment_allocations.csv": ["allocation_id", "payment_id", "obligation_id",
                                "allocated_mxn", "method", "allocated_at"],
    "matching_sessions.csv": ["session_id", "company_id", "started_at", "minutes",
                              "payments_linked"],
    "data_coverage.csv": ["company_id", "source", "period_start", "period_end", "status",
                          "reason"],
    "monthly_economics.csv": ["company_id", "month", "settled_payments", "credit_funded_mxn",
                              "payment_fee_revenue_mxn", "financing_fee_revenue_mxn",
                              "cost_of_funds_mxn", "provider_cost_mxn", "support_contacts",
                              "support_cost_mxn", "contribution_mxn"],
    "dashboard_snapshot.csv": ["cohort_month", "tenure_period", "cohort_size",
                               "companies_with_payment", "retention_pct", "metric_version"],
}

DEFAULTS = {
    "companies.csv": {"acquisition_channel": "SALES", "industry": "RETAIL",
                      "state": "JALISCO", "employee_band": "11-50", "finance_team_size": "2",
                      "erp_type": "NONE", "has_own_funds_account": "Y",
                      "credit_line_mxn": "100000.00", "analytics_consent": "Y"},
    "obligations.csv": {"obligation_type": "SUPPLIER_INVOICE", "supplier_id": "SUP-1",
                        "source": "SAT_SYNC", "issued_at": "2026-01-01",
                        "due_source": "TERMS_DEFAULT", "amount_mxn": "100.00"},
    "payments.csv": {"origin": "SINGLE", "funding": "CREDIT_LINE", "provider": "PROV_A",
                     "amount_mxn": "100.00", "status": "SETTLED", "fee_mxn": "9.00"},
    "payment_allocations.csv": {"allocated_mxn": "100.00", "method": "AUTO"},
    "matching_sessions.csv": {"minutes": "10", "payments_linked": "1"},
    "data_coverage.csv": {"source": "SAT_SYNC", "status": "COMPLETE"},
    "monthly_economics.csv": {"settled_payments": "0", "credit_funded_mxn": "0.00",
                              "payment_fee_revenue_mxn": "0.00",
                              "financing_fee_revenue_mxn": "0.00",
                              "cost_of_funds_mxn": "0.00", "provider_cost_mxn": "0.00",
                              "support_contacts": "0", "support_cost_mxn": "0.00",
                              "contribution_mxn": "0.00"},
    "dashboard_snapshot.csv": {},
}

_counter = [0]


def _next(prefix):
    _counter[0] += 1
    return "%s-%06d" % (prefix, _counter[0])


# ---- row builders ---------------------------------------------------------

def company(cid, activated_at="2025-06-01 10:00:00", **kw):
    return dict(company_id=cid, activated_at=activated_at, **kw)


def obligation(cid, due_at, amount="100.00", channel="", settled_at=None, **kw):
    if settled_at is None:
        settled_at = (due_at + " 12:00:00") if channel else ""
    row = dict(obligation_id=kw.pop("obligation_id", _next("OBL")), company_id=cid,
               due_at=due_at, amount_mxn=amount, settled_channel=channel,
               settled_at=settled_at)
    row.update(kw)
    return row


def payment(cid, created_at, status="SETTLED", payment_id=None, **kw):
    row = dict(payment_id=payment_id or _next("PAY"), company_id=cid,
               created_at=created_at, status=status)
    row.update(kw)
    return row


def allocation(payment_id, method="AUTO", allocated_at="2026-04-15 10:00:00",
               obligation_id="OBL-X", **kw):
    row = dict(allocation_id=_next("ALC"), payment_id=payment_id,
               obligation_id=obligation_id, method=method, allocated_at=allocated_at)
    row.update(kw)
    return row


def coverage(cid, start="2025-01-01", end="2026-07-05", status="COMPLETE",
             source="SAT_SYNC", reason=""):
    return dict(company_id=cid, source=source, period_start=start, period_end=end,
                status=status, reason=reason)


def economics(cid, month, contribution):
    return dict(company_id=cid, month=month, contribution_mxn=contribution)


def lapsed_base(cid):
    """Rows for a company that, with nothing else, ends up LAPSED:
    mature, full COMPLETE coverage, obligations due in April and May, no payment."""
    return {
        "companies": [company(cid)],
        "data_coverage": [coverage(cid)],
        "obligations": [obligation(cid, "2026-04-10"), obligation(cid, "2026-05-10")],
    }


def merge(*parts):
    out = {}
    for p in parts:
        for k, v in p.items():
            out.setdefault(k, []).extend(v)
    return out


# ---- writer ---------------------------------------------------------------

def write_packet(testcase=None, companies=(), obligations=(), payments=(),
                 payment_allocations=(), matching_sessions=(), data_coverage=(),
                 monthly_economics=(), dashboard_snapshot=(), bom=False, crlf=False,
                 extra_columns=False, reverse_columns=False, lower_codes=False,
                 skip_files=(), drop_columns=None, folder=None):
    """Write the eight files into a new temp folder and return its path.

    If `testcase` is given the folder is removed at the end of the test.
    """
    if folder is None:
        folder = tempfile.mkdtemp(prefix="billpay_test_")
        if testcase is not None:
            testcase.addCleanup(shutil.rmtree, folder, True)
    tables = {
        "companies.csv": companies, "obligations.csv": obligations,
        "payments.csv": payments, "payment_allocations.csv": payment_allocations,
        "matching_sessions.csv": matching_sessions, "data_coverage.csv": data_coverage,
        "monthly_economics.csv": monthly_economics,
        "dashboard_snapshot.csv": dashboard_snapshot,
    }
    drop_columns = drop_columns or {}
    for fname, rows in tables.items():
        if fname in skip_files:
            continue
        header = [h for h in HEADERS[fname] if h not in drop_columns.get(fname, ())]
        if extra_columns:
            header = ["zz_note"] + header + ["yy_extra"]
        if reverse_columns:
            header = list(reversed(header))
        full = []
        for r in rows:
            row = dict(DEFAULTS[fname])
            row.update(r)
            if lower_codes:
                for k in ("status", "method", "settled_channel"):
                    if k in row and row[k]:
                        row[k] = row[k].lower()
            row.setdefault("zz_note", "x, \"quoted\"")
            row.setdefault("yy_extra", "extra")
            full.append(row)
        write_csv(os.path.join(folder, fname), header, full, bom=bom, crlf=crlf)
    return folder


def write_csv(path, header, rows, bom=False, crlf=False):
    with open(path, "w", newline="", encoding="utf-8-sig" if bom else "utf-8") as fh:
        w = csv.DictWriter(fh, fieldnames=header, extrasaction="ignore", restval="",
                           lineterminator="\r\n" if crlf else "\n")
        w.writeheader()
        for r in rows:
            w.writerow(r)


def read_csv(path):
    with open(path, newline="", encoding="utf-8-sig") as fh:
        return list(csv.DictReader(fh))


def copy_data(testcase):
    """A private copy of data/ that a test may alter."""
    folder = tempfile.mkdtemp(prefix="billpay_data_")
    testcase.addCleanup(shutil.rmtree, folder, True)
    for f in os.listdir(DATA):
        if f.endswith(".csv"):
            shutil.copy(os.path.join(DATA, f), os.path.join(folder, f))
    return folder


# ---- runners --------------------------------------------------------------

def run_billpay(folder, cfg=None):
    """billpay.review on `folder`, as {company_id: {column: str}}."""
    from billpay.io import load_folder
    from billpay.review import review
    ds = load_folder(folder)
    rows = review(ds) if cfg is None else review(ds, cfg)
    return {r.company_id: r.as_csv() for r in rows}
