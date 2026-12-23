"""company_review.csv: the five columns of Annex 1, one row per company.

Every function here is deterministic and uses only the packet. No model is
involved. Each row also carries `reasons`, a plain explanation of which rule
decided the state, so any row can be defended.

Interpretation decisions are listed in docs/assumptions.md.
"""
import csv
import os
from collections import defaultdict
from dataclasses import dataclass, field
from datetime import timedelta
from decimal import ROUND_HALF_UP, Decimal
from typing import Dict, List, Optional

from .config import DEFAULT, Config
from .io import Dataset

COLUMNS = ["company_id", "retention_state", "billpay_share_3m",
           "not_auto_matched_share_3m", "contribution_3m_mxn"]

IMMATURE = "IMMATURE"
ACTIVE = "ACTIVE"
INSUFFICIENT_DATA = "INSUFFICIENT_DATA"
NOT_DUE = "NOT_DUE"
LAPSED = "LAPSED"
STATES = [IMMATURE, ACTIVE, INSUFFICIENT_DATA, NOT_DUE, LAPSED]

THREE = Decimal("0.001")
TWO = Decimal("0.01")


@dataclass
class ReviewRow:
    company_id: str
    retention_state: str
    billpay_share_3m: Optional[Decimal]
    not_auto_matched_share_3m: Optional[Decimal]
    contribution_3m_mxn: Decimal
    reasons: List[str] = field(default_factory=list)
    detail: Dict[str, object] = field(default_factory=dict)

    def as_csv(self) -> Dict[str, str]:
        return {
            "company_id": self.company_id,
            "retention_state": self.retention_state,
            "billpay_share_3m": fmt(self.billpay_share_3m, THREE),
            "not_auto_matched_share_3m": fmt(self.not_auto_matched_share_3m, THREE),
            "contribution_3m_mxn": fmt(self.contribution_3m_mxn, TWO),
        }


def fmt(value: Optional[Decimal], quantum: Decimal) -> str:
    """Decimal point, no thousands separator, empty when there is no base."""
    if value is None:
        return ""
    out = value.quantize(quantum, rounding=ROUND_HALF_UP)
    if out == 0:
        out = abs(out)  # never print "-0.00"
    return format(out, "f")


class Index:
    """The packet grouped by company, built once."""

    def __init__(self, ds: Dataset):
        self.companies = {}
        for c in ds.companies:
            self.companies.setdefault(c["company_id"], c)
        self.payments = defaultdict(list)
        for p in ds.payments:
            self.payments[p["company_id"]].append(p)
        self.obligations = defaultdict(list)
        for o in ds.obligations:
            self.obligations[o["company_id"]].append(o)
        self.coverage = defaultdict(list)
        for r in ds.data_coverage:
            self.coverage[r["company_id"]].append(r)
        self.economics = defaultdict(list)
        for m in ds.monthly_economics:
            self.economics[m["company_id"]].append(m)
        self.methods = defaultdict(set)
        for a in ds.payment_allocations:
            self.methods[a["payment_id"]].add(a["method"])


def _settled(p) -> bool:
    return p["status"] == "SETTLED" and p["created_at"] is not None


def uncovered_days(coverage: List[dict], cfg: Config) -> List:
    """Days of the coverage window that sit inside no COMPLETE period (any source)."""
    periods = [(r["period_start"], r["period_end"]) for r in coverage
               if r["status"] == "COMPLETE" and r["period_start"] and r["period_end"]]
    out = []
    day = cfg.coverage_from
    while day <= cfg.coverage_to:
        if not any(start <= day <= end for start, end in periods):
            out.append(day)
        day += timedelta(days=1)
    return out


def retention_state(company: dict, ix: Index, cfg: Config):
    """Return (state, reasons). The first rule that applies wins."""
    cid = company["company_id"]
    activated = company["activated_at"]

    # (1) IMMATURE
    if activated is not None and activated >= cfg.immature_from:
        return IMMATURE, ["rule 1: activated %s, on or after %s"
                          % (activated, cfg.immature_from)]

    # (2) ACTIVE
    recent = [p for p in ix.payments.get(cid, [])
              if _settled(p) and cfg.active_from <= p["created_at"] <= cfg.active_to]
    need = max(1, cfg.active_min_payments)
    n_recent = len({p["payment_id"] for p in recent})  # distinct payments, not rows
    if n_recent >= need:
        last = max(p["created_at"] for p in recent)
        return ACTIVE, ["rule 2: %d settled payment(s) created %s to %s, last on %s"
                        % (n_recent, cfg.active_from.date(), cfg.active_to.date(), last)]
    if not recent:
        reasons = ["rule 2 not met: no settled payment created %s to %s"
                   % (cfg.active_from.date(), cfg.active_to.date())]
    else:
        reasons = ["rule 2 not met: only %d settled payment(s) created %s to %s, %d needed"
                   % (n_recent, cfg.active_from.date(), cfg.active_to.date(), need)]

    # (3) INSUFFICIENT_DATA
    gaps = uncovered_days(ix.coverage.get(cid, []), cfg)
    if gaps:
        bad = [r for r in ix.coverage.get(cid, []) if r["status"] != "COMPLETE"]
        why = ", ".join(("%s %s to %s %s" % (r["status"], r["period_start"], r["period_end"],
                                              r["reason"] or "")).strip() for r in bad)
        return INSUFFICIENT_DATA, reasons + [
            "rule 3: %d day(s) of %s to %s not inside a COMPLETE period (first %s)%s"
            % (len(gaps), cfg.coverage_from, cfg.coverage_to, gaps[0],
               "; " + why if why else "")]
    reasons.append("rule 3 not met: coverage COMPLETE every day %s to %s"
                   % (cfg.coverage_from, cfg.coverage_to))

    # (4) NOT_DUE
    due_months = {o["due_at"].strftime("%Y-%m") for o in ix.obligations.get(cid, [])
                  if o["due_at"] is not None}
    hit = [m for m in cfg.due_months if m in due_months]
    if len(hit) < cfg.not_due_min_months:
        return NOT_DUE, reasons + [
            "rule 4: only %d of %s have an obligation due (%s)"
            % (len(hit), "/".join(cfg.due_months), ", ".join(hit) or "none")]
    reasons.append("rule 4 not met: obligations due in %s" % ", ".join(hit))

    # (5) LAPSED
    settled = [p["created_at"] for p in ix.payments.get(cid, []) if _settled(p)]
    last = max(settled) if settled else None
    return LAPSED, reasons + ["rule 5: lapsed; last settled payment %s" % (last or "never")]


def billpay_share(obligations: List[dict], cfg: Config) -> Optional[Decimal]:
    num = den = Decimal(0)
    for o in obligations:
        due = o["due_at"]
        if due is None or not (cfg.share_from <= due <= cfg.share_to):
            continue
        if o["settled_channel"] not in ("BILLPAY", "OUTSIDE") or o["amount_mxn"] is None:
            continue
        den += o["amount_mxn"]
        if o["settled_channel"] == "BILLPAY":
            num += o["amount_mxn"]
    if den == 0:
        return None
    return num / den


def not_auto_matched_share(payments: List[dict], methods, cfg: Config) -> Optional[Decimal]:
    window = [p for p in payments
              if _settled(p) and cfg.match_from <= p["created_at"] <= cfg.match_to]
    if not window:
        return None
    not_auto = sum(1 for p in window if "AUTO" not in methods.get(p["payment_id"], ()))
    return Decimal(not_auto) / Decimal(len(window))


def contribution(economics: List[dict], cfg: Config) -> Decimal:
    months = set(cfg.contribution_months)
    return sum((m["contribution_mxn"] or Decimal(0) for m in economics
                if m["month"] in months), Decimal(0))


def review(ds: Dataset, cfg: Config = DEFAULT) -> List[ReviewRow]:
    ix = Index(ds)
    rows = []
    for cid, company in ix.companies.items():
        state, reasons = retention_state(company, ix, cfg)
        rows.append(ReviewRow(
            company_id=cid,
            retention_state=state,
            billpay_share_3m=billpay_share(ix.obligations.get(cid, []), cfg),
            not_auto_matched_share_3m=not_auto_matched_share(
                ix.payments.get(cid, []), ix.methods, cfg),
            contribution_3m_mxn=contribution(ix.economics.get(cid, []), cfg),
            reasons=reasons,
        ))
    return rows


def write_csv(rows: List[ReviewRow], path: str) -> None:
    folder = os.path.dirname(os.path.abspath(path))
    os.makedirs(folder, exist_ok=True)
    with open(path, "w", newline="", encoding="utf-8") as handle:
        writer = csv.DictWriter(handle, fieldnames=COLUMNS, lineterminator="\n")
        writer.writeheader()
        for r in rows:
            writer.writerow(r.as_csv())
