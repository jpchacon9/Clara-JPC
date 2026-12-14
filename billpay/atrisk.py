"""At-risk worklist: ACTIVE mid-size companies drowning in unlinked payments.

Who: companies that are ACTIVE under the review rules (billpay.review) and look
mid-size (finance_team_size >= 3, or 51-250 / 251+ employees). These are the
customers whose accounts payable analyst does a month-end close and loses
about 50 minutes for every payment linked by hand (Annex 6, E02, E06).

Flag when, among SETTLED payments, the share with no AUTO allocation is:
  * high:   >= 20% in the last 90 days before the cut (7 Apr to 5 Jul 2026), or
  * rising: Q2 2026 minus Q1 2026 >= +10 points, or
  * bulk files are growing: payments per bulk file in Q2 >= 1.25 x Q1 and
    at least one bulk payment of the last 90 days went unlinked.
A minimum of 5 settled payments in the 90 days avoids flagging on 1 of 2.

Priority = contribution_3m_mxn (money at stake, from the review) x risk, where
risk = unlinked share (90 days) + rise in points (if any) + 0.10 if bulk files grow.

Deterministic, standard library only. Text cells are neutralised against CSV
injection; numeric cells are never touched.
"""
import csv
import os
from collections import Counter, defaultdict
from dataclasses import dataclass
from datetime import datetime
from typing import List, Optional

from .config import DEFAULT, Config
from .matching import HIGH, get_context, neutralise, rank_payment, LIVE
from .review import ACTIVE, Index, contribution, retention_state

MID_BANDS = {"51-250", "251+"}


@dataclass(frozen=True)
class RiskParams:
    recent_from: datetime = datetime(2026, 4, 7, 0, 0, 0)
    recent_to: datetime = datetime(2026, 7, 5, 23, 59, 59)
    q1_from: datetime = datetime(2026, 1, 1, 0, 0, 0)
    q1_to: datetime = datetime(2026, 3, 31, 23, 59, 59)
    q2_from: datetime = datetime(2026, 4, 1, 0, 0, 0)
    q2_to: datetime = datetime(2026, 6, 30, 23, 59, 59)
    high_share: float = 0.20
    rise_points: float = 0.10
    bulk_growth: float = 1.25
    min_payments: int = 5
    min_team: int = 3


DEFAULT_RISK = RiskParams()

COLUMNS = ["company_id", "employee_band", "finance_team_size", "erp_type", "main_provider",
           "settled_90d", "unlinked_90d", "unlinked_count_90d", "unlinked_q1", "unlinked_q2",
           "unlinked_count_q2", "est_minutes_month", "contribution_3m_mxn", "bulk_v1_share",
           "bulk_per_file_q1", "bulk_per_file_q2", "open_suggestions_high", "risk_flags",
           "priority", "suggested_action"]
TEXT_COLUMNS = {"company_id", "employee_band", "erp_type", "main_provider", "risk_flags",
                "suggested_action"}


def is_mid_size(company: dict, params: RiskParams = DEFAULT_RISK) -> bool:
    team = company.get("finance_team_size") or 0
    return team >= params.min_team or company.get("employee_band") in MID_BANDS


def _share(payments, methods):
    if not payments:
        return None, 0
    n = sum(1 for p in payments if "AUTO" not in methods.get(p["payment_id"], ()))
    return n / len(payments), n


def _per_file(payments):
    batches = Counter(p["batch_id"] for p in payments
                      if p["batch_id"] and p["origin"] in ("BULK_FILE", "BULK_FILE_V2"))
    if not batches:
        return None
    return sum(batches.values()) / len(batches)


def _r(x, nd=3):
    return None if x is None else round(x, nd)


def company_risk(company: dict, ix: Index, ctx=None, cfg: Config = DEFAULT,
                 params: RiskParams = DEFAULT_RISK) -> dict:
    """All the at-risk measures for one company, flagged or not (JSON-serialisable)."""
    cid = company["company_id"]
    settled = [p for p in ix.payments.get(cid, [])
               if p["status"] == "SETTLED" and p["created_at"] is not None]

    def window(a, b):
        return [p for p in settled if a <= p["created_at"] <= b]

    recent = window(params.recent_from, params.recent_to)
    q1 = window(params.q1_from, params.q1_to)
    q2 = window(params.q2_from, params.q2_to)
    s90, n90 = _share(recent, ix.methods)
    s1, _ = _share(q1, ix.methods)
    s2, n2 = _share(q2, ix.methods)
    per_q1, per_q2 = _per_file(q1), _per_file(q2)
    providers = Counter(p["provider"] for p in recent)
    main_provider = sorted(providers.items(), key=lambda kv: (-kv[1], kv[0]))[0][0] if providers else ""
    bulk_v1 = (sum(1 for p in recent if p["origin"] == "BULK_FILE") / len(recent)) if recent else None
    unlinked_recent = [p for p in recent if "AUTO" not in ix.methods.get(p["payment_id"], ())]
    unlinked_origin = Counter(p["origin"] for p in unlinked_recent)

    mpl = ctx.minutes_per_link if ctx is not None else 50.0
    open_high = 0
    if ctx is not None:
        for p in settled:
            if ix.methods.get(p["payment_id"]):
                continue  # linked already (AUTO or MANUAL)
            ranked = rank_payment(p, ctx, mode=LIVE)
            if ranked and ranked[0]["confidence"] == HIGH:
                open_high += 1

    flags = []
    enough = len(recent) >= params.min_payments
    if enough and s90 is not None and s90 >= params.high_share:
        flags.append("high: %d%% of %d payments in 90 days not auto-linked" % (round(100 * s90), len(recent)))
    rise = (s2 - s1) if (s1 is not None and s2 is not None and len(q1) >= 3) else None
    if enough and rise is not None and rise >= params.rise_points:
        flags.append("rising: %+d points Q2 vs Q1" % round(100 * rise))
    # Bigger bulk files only matter if some bulk payments already go unlinked
    # (a company that fills the UUID column links everything, however big the file).
    growing = (per_q1 is not None and per_q2 is not None
               and per_q2 >= params.bulk_growth * per_q1 and per_q2 >= 2
               and unlinked_origin.get("BULK_FILE", 0) > 0)
    if enough and growing:
        flags.append("bulk files growing: %.1f -> %.1f payments per file" % (per_q1, per_q2))

    contrib = contribution(ix.economics.get(cid, []), cfg)
    risk = (s90 or 0.0) + max(0.0, rise or 0.0) + (0.10 if growing else 0.0)
    priority = max(float(contrib), 0.0) * risk

    actions = []
    if bulk_v1 is not None and (bulk_v1 >= 0.25 or growing) and unlinked_origin.get("BULK_FILE"):
        actions.append("Move to the UUID bulk template (BULK_FILE_V2); call before the July month-end close")
    if open_high:
        actions.append("Review %d suggested link%s with the customer (~%d min of hand linking)"
                       % (open_high, "" if open_high == 1 else "s", round(open_high * mpl)))
    if main_provider == "PROV_A" and unlinked_origin.get("BULK_FILE"):
        actions.append("Provider A bulk files: retry links on the next-day per-transfer detail")
    if unlinked_origin.get("SINGLE", 0) > unlinked_origin.get("BULK_FILE", 0):
        actions.append("Show how to pick the invoice when paying one by one (or pay from the invoices inbox)")
    if not actions:
        actions.append("Walk the AP analyst through the matching screen before month-end")

    return {
        "company_id": cid,
        "employee_band": company.get("employee_band") or "",
        "finance_team_size": company.get("finance_team_size"),
        "erp_type": company.get("erp_type") or "",
        "main_provider": main_provider,
        "settled_90d": len(recent),
        "unlinked_90d": _r(s90),
        "unlinked_count_90d": n90,
        "unlinked_q1": _r(s1),
        "unlinked_q2": _r(s2),
        "unlinked_count_q2": n2,
        "est_minutes_month": round(n90 / 3.0 * mpl, 1),
        "contribution_3m_mxn": round(float(contrib), 2),
        "bulk_v1_share": _r(bulk_v1),
        "bulk_per_file_q1": _r(per_q1, 2),
        "bulk_per_file_q2": _r(per_q2, 2),
        "open_suggestions_high": open_high,
        "risk_flags": "; ".join(flags),
        "priority": round(priority, 2),
        "suggested_action": "; ".join(actions),
        "flagged": bool(flags),
    }


def at_risk(ds, index: Optional[Index] = None, ctx=None, cfg: Config = DEFAULT,
            params: RiskParams = DEFAULT_RISK) -> List[dict]:
    """Flagged ACTIVE mid-size companies, highest priority first."""
    ctx = get_context(ds, index=index, ctx=ctx)
    ix = ctx.ix
    rows = []
    for cid, company in ix.companies.items():
        if not is_mid_size(company, params):
            continue
        state, _ = retention_state(company, ix, cfg)
        if state != ACTIVE:
            continue
        row = company_risk(company, ix, ctx, cfg, params)
        if row["flagged"]:
            rows.append(row)
    rows.sort(key=lambda r: (-r["priority"], -r["unlinked_count_90d"], r["company_id"]))
    return rows


def _cell(key, value):
    if value is None:
        return ""
    if key in TEXT_COLUMNS:
        return neutralise(str(value))
    return value


def write_at_risk(rows: List[dict], path: str) -> None:
    parent = os.path.dirname(path)
    if parent:
        os.makedirs(parent, exist_ok=True)
    with open(path, "w", newline="", encoding="utf-8") as handle:
        writer = csv.DictWriter(handle, fieldnames=COLUMNS, lineterminator="\n",
                                extrasaction="ignore")
        writer.writeheader()
        for r in rows:
            writer.writerow({k: _cell(k, r.get(k)) for k in COLUMNS})
