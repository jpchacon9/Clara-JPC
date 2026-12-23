"""Independent reference implementation of company_review.csv (dual implementation).

Written straight from Annex 1 of the case, WITHOUT reading or importing billpay.
Standard library only (csv, datetime, decimal). Python 3.9 compatible.

Interpretation decisions taken here (also listed in docs/assumptions.md):
- All timestamps are naive local (Mexico City) times; no timezone conversion.
- Codes (status, method, settled_channel) are compared after strip().upper().
- Date-only values (due_at, period_start, period_end) are compared as dates; a
  datetime value in those columns is truncated to its date.
- Rule windows are closed intervals at second precision:
  IMMATURE   activated_at >= 2026-01-08 00:00:00
  ACTIVE     at least 2 distinct SETTLED payments (payment_id) with
             2026-05-01 00:00:00 <= created_at <= 2026-07-05 23:59:59
             (Annex 1 says one; the live change raised it to two)
  coverage   every day 2026-04-01..2026-06-30 inside the UNION of COMPLETE periods
             (all sources pooled; PARTIAL / DISCONNECTED never cover)
  NOT_DUE    < 2 of {Apr, May, Jun 2026} contain an obligation due_at
             (any obligation_type, any settlement status)
- billpay_share_3m: obligations due 2026-04-01..2026-06-30 with channel BILLPAY or
  OUTSIDE; sum(BILLPAY amount) / sum(amount). Empty if no such obligation, or if
  their total amount is 0 (division undefined).
- not_auto_matched_share_3m: SETTLED payments created 2026-04-01 00:00:00 ..
  2026-06-30 23:59:59; a payment is auto-matched if it has at least one allocation
  row with method AUTO, whatever its allocated_at (July links count: "as it is at
  the cut"). Payments without allocations are not auto-matched.
- contribution_3m_mxn: sum of contribution_mxn for months 2026-04, 2026-05,
  2026-06; 0.00 when the company has no such rows.
- Rounding: Decimal ROUND_HALF_UP to 3 (shares) / 2 (amounts) decimals; "-0.00"
  is normalised to "0.00".
- Rows in other files for company_ids absent from companies.csv are ignored.
"""
import csv
import os
from datetime import date, datetime, timedelta
from decimal import Decimal, ROUND_HALF_UP

COLUMNS = [
    "company_id",
    "retention_state",
    "billpay_share_3m",
    "not_auto_matched_share_3m",
    "contribution_3m_mxn",
]

IMMATURE_FROM = datetime(2026, 1, 8, 0, 0, 0)
ACTIVE_FROM = datetime(2026, 5, 1, 0, 0, 0)
ACTIVE_TO = datetime(2026, 7, 5, 23, 59, 59)
ACTIVE_MIN_PAYMENTS = 2
WIN_FROM_D = date(2026, 4, 1)
WIN_TO_D = date(2026, 6, 30)
WIN_FROM_DT = datetime(2026, 4, 1, 0, 0, 0)
WIN_TO_DT = datetime(2026, 6, 30, 23, 59, 59)
MONTHS = ("2026-04", "2026-05", "2026-06")


def _rows(folder, name):
    path = os.path.join(folder, name)
    with open(path, newline="", encoding="utf-8-sig") as fh:
        reader = csv.DictReader(fh)
        out = []
        for raw in reader:
            out.append({(k or "").strip().lower(): (v or "").strip() for k, v in raw.items()})
        return out


def _dt(s):
    s = s.strip().replace("T", " ")
    if not s:
        return None
    if len(s) == 10:
        return datetime.strptime(s, "%Y-%m-%d")
    return datetime.strptime(s[:19], "%Y-%m-%d %H:%M:%S")


def _d(s):
    v = _dt(s)
    return v.date() if v is not None else None


def _q(value, places):
    exp = Decimal(1).scaleb(-places)
    r = value.quantize(exp, rounding=ROUND_HALF_UP)
    if r == 0:
        r = abs(r)
    return format(r, "f")


def reference_review(folder):
    """Return {company_id: {column: string}} for every company in companies.csv."""
    companies = []
    seen = set()
    activated = {}
    for r in _rows(folder, "companies.csv"):
        cid = r["company_id"]
        if cid in seen:
            continue
        seen.add(cid)
        companies.append(cid)
        activated[cid] = _dt(r["activated_at"])

    # payments
    pay_company = {}
    active_ids = {c: set() for c in companies}
    window_payments = {c: [] for c in companies}
    for r in _rows(folder, "payments.csv"):
        cid = r["company_id"]
        if cid not in seen or r["status"].upper() != "SETTLED":
            continue
        created = _dt(r["created_at"])
        pay_company[r["payment_id"]] = cid
        if ACTIVE_FROM <= created <= ACTIVE_TO:
            active_ids[cid].add(r["payment_id"])
        if WIN_FROM_DT <= created <= WIN_TO_DT:
            window_payments[cid].append(r["payment_id"])

    auto = set()
    for r in _rows(folder, "payment_allocations.csv"):
        if r["method"].upper() == "AUTO":
            auto.add(r["payment_id"])

    # coverage: set of covered days in the window per company
    covered = {c: set() for c in companies}
    for r in _rows(folder, "data_coverage.csv"):
        cid = r["company_id"]
        if cid not in seen or r["status"].upper() != "COMPLETE":
            continue
        start = max(_d(r["period_start"]), WIN_FROM_D)
        end = min(_d(r["period_end"]), WIN_TO_D)
        day = start
        while day <= end:
            covered[cid].add(day)
            day += timedelta(days=1)
    n_days = (WIN_TO_D - WIN_FROM_D).days + 1

    # obligations
    due_months = {c: set() for c in companies}
    bp_amount = {c: Decimal(0) for c in companies}
    tot_amount = {c: Decimal(0) for c in companies}
    has_base = {c: False for c in companies}
    for r in _rows(folder, "obligations.csv"):
        cid = r["company_id"]
        if cid not in seen:
            continue
        due = _d(r["due_at"])
        if due is None or not (WIN_FROM_D <= due <= WIN_TO_D):
            continue
        due_months[cid].add(due.month)
        ch = r["settled_channel"].upper()
        if ch in ("BILLPAY", "OUTSIDE"):
            amt = Decimal(r["amount_mxn"])
            has_base[cid] = True
            tot_amount[cid] += amt
            if ch == "BILLPAY":
                bp_amount[cid] += amt

    contrib = {c: Decimal(0) for c in companies}
    for r in _rows(folder, "monthly_economics.csv"):
        cid = r["company_id"]
        if cid in seen and r["month"][:7] in MONTHS:
            contrib[cid] += Decimal(r["contribution_mxn"] or "0")

    out = {}
    for cid in companies:
        if activated[cid] >= IMMATURE_FROM:
            state = "IMMATURE"
        elif len(active_ids[cid]) >= ACTIVE_MIN_PAYMENTS:
            state = "ACTIVE"
        elif len(covered[cid]) < n_days:
            state = "INSUFFICIENT_DATA"
        elif len(due_months[cid]) < 2:
            state = "NOT_DUE"
        else:
            state = "LAPSED"

        if has_base[cid] and tot_amount[cid] != 0:
            bshare = _q(bp_amount[cid] / tot_amount[cid], 3)
        else:
            bshare = ""

        pays = window_payments[cid]
        if pays:
            not_auto = sum(1 for p in pays if p not in auto)
            nshare = _q(Decimal(not_auto) / Decimal(len(pays)), 3)
        else:
            nshare = ""

        out[cid] = {
            "company_id": cid,
            "retention_state": state,
            "billpay_share_3m": bshare,
            "not_auto_matched_share_3m": nshare,
            "contribution_3m_mxn": _q(contrib[cid], 2),
        }
    return out


if __name__ == "__main__":
    import sys
    from collections import Counter

    res = reference_review(sys.argv[1] if len(sys.argv) > 1 else "data")
    print(len(res), Counter(r["retention_state"] for r in res.values()))
