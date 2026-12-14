"""Load and validate the eight CSV files of the packet.

The loader is the data contract for the rest of the package:

* It fails loudly (DataError) when a file or a required column is missing.
  It never returns a silent partial result.
* It tolerates what a different export of the same files could bring:
  UTF-8 BOM, CRLF line ends, extra columns, columns in another order,
  surrounding whitespace, lower-case codes, empty files with only a header,
  and an ISO "T" between date and time.
* Values it cannot parse become None and are reported as warnings.

Only the standard library is used, so the tool runs offline on Python 3.9+.
"""
import csv
import os
from collections import Counter
from dataclasses import dataclass, field
from datetime import date, datetime
from decimal import Decimal, InvalidOperation
from typing import Dict, List, Optional

FILES = {
    "companies": "companies.csv",
    "obligations": "obligations.csv",
    "payments": "payments.csv",
    "payment_allocations": "payment_allocations.csv",
    "matching_sessions": "matching_sessions.csv",
    "data_coverage": "data_coverage.csv",
    "monthly_economics": "monthly_economics.csv",
    "dashboard_snapshot": "dashboard_snapshot.csv",
}

# Columns each file must have. Extra columns are ignored.
REQUIRED = {
    "companies": ["company_id", "activated_at", "acquisition_channel", "offer_code",
                  "offer_ends_at", "industry", "state", "employee_band",
                  "finance_team_size", "erp_type", "has_own_funds_account",
                  "credit_line_mxn", "analytics_consent"],
    "obligations": ["obligation_id", "company_id", "obligation_type", "supplier_id",
                    "source", "issued_at", "due_at", "due_source", "amount_mxn",
                    "settled_at", "settled_channel", "channel_source"],
    "payments": ["payment_id", "company_id", "created_at", "origin", "batch_id",
                 "funding", "provider", "amount_mxn", "status", "fee_mxn"],
    "payment_allocations": ["allocation_id", "payment_id", "obligation_id",
                            "allocated_mxn", "method", "allocated_at"],
    "matching_sessions": ["session_id", "company_id", "started_at", "minutes",
                          "payments_linked"],
    "data_coverage": ["company_id", "source", "period_start", "period_end", "status",
                      "reason"],
    "monthly_economics": ["company_id", "month", "settled_payments", "credit_funded_mxn",
                          "payment_fee_revenue_mxn", "financing_fee_revenue_mxn",
                          "cost_of_funds_mxn", "provider_cost_mxn", "support_contacts",
                          "support_cost_mxn", "contribution_mxn"],
    "dashboard_snapshot": ["cohort_month", "tenure_period", "cohort_size",
                           "companies_with_payment", "retention_pct", "metric_version"],
}

# Code columns: compared in upper case so "settled" and "SETTLED" mean the same.
CODES = {
    "companies": ["acquisition_channel", "offer_code", "industry", "state",
                  "employee_band", "erp_type", "has_own_funds_account",
                  "analytics_consent"],
    "obligations": ["obligation_type", "source", "due_source", "settled_channel",
                    "channel_source"],
    "payments": ["origin", "funding", "provider", "status"],
    "payment_allocations": ["method"],
    "data_coverage": ["source", "status", "reason"],
}

DATETIMES = {
    "companies": ["activated_at", "offer_ends_at"],
    "obligations": ["settled_at"],
    "payments": ["created_at"],
    "payment_allocations": ["allocated_at"],
    "matching_sessions": ["started_at"],
}
DATES = {
    "obligations": ["issued_at", "due_at"],
    "data_coverage": ["period_start", "period_end"],
}
DECIMALS = {
    "companies": ["credit_line_mxn"],
    "obligations": ["amount_mxn"],
    "payments": ["amount_mxn", "fee_mxn"],
    "payment_allocations": ["allocated_mxn"],
    "monthly_economics": ["credit_funded_mxn", "payment_fee_revenue_mxn",
                          "financing_fee_revenue_mxn", "cost_of_funds_mxn",
                          "provider_cost_mxn", "support_cost_mxn", "contribution_mxn"],
    "dashboard_snapshot": ["retention_pct"],
}
INTS = {
    "companies": ["finance_team_size"],
    "matching_sessions": ["minutes", "payments_linked"],
    "monthly_economics": ["settled_payments", "support_contacts"],
    "dashboard_snapshot": ["tenure_period", "cohort_size", "companies_with_payment"],
}

# Values the annexes define. Anything else is reported, never fatal.
KNOWN = {
    ("payments", "status"): {"SETTLED", "REJECTED"},
    ("payment_allocations", "method"): {"AUTO", "MANUAL"},
    ("obligations", "settled_channel"): {"BILLPAY", "OUTSIDE", "UNKNOWN", ""},
    ("data_coverage", "status"): {"COMPLETE", "PARTIAL", "DISCONNECTED"},
}


class DataError(Exception):
    """The folder cannot be reviewed: a file or a required column is missing."""


@dataclass
class Dataset:
    folder: str
    tables: Dict[str, List[dict]]
    warnings: List[str] = field(default_factory=list)

    def __getattr__(self, name):
        tables = self.__dict__.get("tables", {})
        if name in tables:
            return tables[name]
        raise AttributeError(name)

    def summary(self) -> Dict[str, int]:
        return {name: len(rows) for name, rows in self.tables.items()}


def parse_datetime(value: str) -> Optional[datetime]:
    value = value.strip()
    if not value:
        return None
    value = value.replace("T", " ").rstrip("Z")
    for fmt in ("%Y-%m-%d %H:%M:%S", "%Y-%m-%d %H:%M:%S.%f", "%Y-%m-%d %H:%M", "%Y-%m-%d"):
        try:
            return datetime.strptime(value, fmt)
        except ValueError:
            continue
    raise ValueError(value)


def parse_date(value: str) -> Optional[date]:
    dt = parse_datetime(value)
    return dt.date() if dt is not None else None


def parse_decimal(value: str) -> Optional[Decimal]:
    value = value.strip()
    if not value:
        return None
    try:
        return Decimal(value.replace(",", ""))
    except InvalidOperation:
        raise ValueError(value)


def parse_int(value: str) -> Optional[int]:
    value = value.strip()
    if not value:
        return None
    return int(Decimal(value))


def _read(path: str, name: str, warnings: List[str]) -> List[dict]:
    with open(path, newline="", encoding="utf-8-sig") as handle:
        reader = csv.reader(handle)
        try:
            header = next(reader)
        except StopIteration:
            raise DataError("%s is empty: it has no header row" % FILES[name])
        header = [h.strip().lower() for h in header]
        missing = [c for c in REQUIRED[name] if c not in header]
        if missing:
            raise DataError("%s is missing column(s): %s" % (FILES[name], ", ".join(missing)))
        index = {c: header.index(c) for c in REQUIRED[name]}
        codes = set(CODES.get(name, []))
        parsers = {}
        for c in DATETIMES.get(name, []):
            parsers[c] = parse_datetime
        for c in DATES.get(name, []):
            parsers[c] = parse_date
        for c in DECIMALS.get(name, []):
            parsers[c] = parse_decimal
        for c in INTS.get(name, []):
            parsers[c] = parse_int

        rows = []
        bad = Counter()
        for line_no, raw in enumerate(reader, start=2):
            if not raw or all(not cell.strip() for cell in raw):
                continue
            row = {}
            for col, i in index.items():
                value = raw[i].strip() if i < len(raw) else ""
                if col in codes:
                    value = value.upper()
                elif col in ("month", "cohort_month"):
                    value = value[:7]
                parser = parsers.get(col)
                if parser is not None:
                    try:
                        value = parser(value)
                    except ValueError:
                        bad[col] += 1
                        value = None
                row[col] = value
            rows.append(row)
        for col, n in bad.items():
            warnings.append("%s: %d value(s) in %s could not be parsed and were left empty"
                            % (FILES[name], n, col))
        return rows


def load_folder(folder: str) -> Dataset:
    """Read the eight files from `folder` and return a validated Dataset."""
    if not os.path.isdir(folder):
        raise DataError("data folder not found: %s" % folder)
    present = {f.lower(): f for f in os.listdir(folder)}
    missing = [fname for fname in FILES.values() if fname not in present]
    if missing:
        raise DataError("missing file(s) in %s: %s" % (folder, ", ".join(missing)))

    warnings: List[str] = []
    tables = {}
    for name, fname in FILES.items():
        tables[name] = _read(os.path.join(folder, present[fname]), name, warnings)

    ds = Dataset(folder=folder, tables=tables, warnings=warnings)
    _check(ds)
    return ds


def _check(ds: Dataset) -> None:
    """Non-fatal consistency checks, reported as warnings."""
    w = ds.warnings
    ids = [c["company_id"] for c in ds.companies]
    dup = len(ids) - len(set(ids))
    if dup:
        w.append("companies.csv: %d duplicated company_id (first row kept)" % dup)
    known = set(ids)
    for name in ("obligations", "payments", "data_coverage", "monthly_economics",
                 "matching_sessions"):
        orphans = sum(1 for r in ds.tables[name] if r["company_id"] not in known)
        if orphans:
            w.append("%s: %d row(s) for companies not in companies.csv (ignored)"
                     % (FILES[name], orphans))
    payment_ids = {p["payment_id"] for p in ds.payments}
    orphan_alloc = sum(1 for a in ds.payment_allocations if a["payment_id"] not in payment_ids)
    if orphan_alloc:
        w.append("payment_allocations.csv: %d row(s) point to unknown payments" % orphan_alloc)
    for (table, col), values in KNOWN.items():
        odd = Counter(r[col] for r in ds.tables[table] if r[col] not in values)
        if odd:
            w.append("%s: unexpected %s value(s) %s" % (FILES[table], col, dict(odd)))
    no_activation = sum(1 for c in ds.companies if c["activated_at"] is None)
    if no_activation:
        w.append("companies.csv: %d company(ies) without activated_at" % no_activation)
