"""Match suggester: which obligations did an unlinked payment probably pay?

For every SETTLED payment with no AUTO allocation (never linked, or linked by
hand later in the matching screen) it ranks candidate obligations of the same
company:

* EXACT      one obligation whose open balance equals the payment to the cent
* REMAINING  one obligation already part-paid; the payment equals what is left
* COMBO      two or three obligations of the same supplier that add up to the
             payment (payments have no supplier_id, so the supplier must be
             shared by the obligations themselves)
* PARTIAL    a simple share (10%, 20%, ..., 25%, 1/3, ...) of a larger invoice

Signals: amount to the cent, due date near the payment, issued on or before the
payment, balance not already allocated to another payment, how many candidates
compete, and (live mode only) what Clara knows about the obligation's
settlement (settled_channel / channel_source / settled_at).

Nothing is applied automatically: each row is a suggestion that a person (the
customer or a CS agent) accepts or rejects in the matching screen.

The backtest replays every payment that was linked MANUALLY: it hides the
payment's own allocations, only uses allocations of other payments made before
the payment was created, never looks at settlement columns (they are written
by the manual link itself, so they would leak the answer), and compares the
ranking with the obligations the customer picked. Deterministic, standard
library only.
"""
import csv
import os
from bisect import bisect_left, bisect_right
from collections import Counter, defaultdict
from dataclasses import dataclass, replace
from datetime import timedelta
from decimal import Decimal
from typing import Dict, List, Optional

from .review import Index

LIVE = "live"
BACKTEST = "backtest"

EXACT = "EXACT"
REMAINING = "REMAINING"
COMBO = "COMBO"
PARTIAL = "PARTIAL"

HIGH = "HIGH"
MEDIUM = "MEDIUM"
LOW = "LOW"

CENT = Decimal("0.01")
DEFAULT_MINUTES_PER_LINK = 50.0  # used only when matching_sessions.csv is empty

# Shares of an invoice a customer plausibly pays in one instalment.
FRACTIONS = tuple(
    [(Decimal(k) / Decimal(10), "%d%%" % (k * 10)) for k in range(1, 10)]
    + [(Decimal(1) / Decimal(4), "25%"), (Decimal(3) / Decimal(4), "75%"),
       (Decimal(1) / Decimal(3), "1/3"), (Decimal(2) / Decimal(3), "2/3")]
)

BASE_SCORE = {EXACT: 60, REMAINING: 60, COMBO: 50, PARTIAL: 35}
KIND_ORDER = {EXACT: 0, REMAINING: 1, COMBO: 2, PARTIAL: 3}

SUGGESTION_COLUMNS = [
    "payment_id", "company_id", "payment_created_at", "payment_amount", "payment_origin",
    "payment_provider", "batch_id", "link_status", "current_link", "rank", "obligation_ids",
    "supplier_id", "matched_amount", "kind", "confidence", "score", "reason",
    "agrees_with_current_link",
]
TEXT_COLUMNS = {"payment_id", "company_id", "payment_created_at", "payment_origin",
                "payment_provider", "batch_id", "link_status", "current_link",
                "obligation_ids", "supplier_id", "kind", "confidence", "reason",
                "agrees_with_current_link"}


@dataclass(frozen=True)
class MatchParams:
    window_days: int = 30      # due_at within payment date +/- window
    max_combo: int = 3         # largest number of invoices in one COMBO
    top_k: int = 3             # suggestions kept per payment
    high_score: int = 80       # score >= high_score -> HIGH
    medium_score: int = 55     # score >= medium_score -> MEDIUM
    max_group_for_triples: int = 60  # skip 3-invoice combos above this supplier group size


DEFAULT_PARAMS = MatchParams()


# --------------------------------------------------------------------------- context

class MatchContext:
    """Everything the matcher needs, built once per dataset (reuse it in the web app)."""

    def __init__(self, ds, index: Optional[Index] = None):
        self.ds = ds
        self.ix = index if index is not None else Index(ds)
        self.payment_by_id = {p["payment_id"]: p for p in ds.payments}
        self.obligation_by_id = {o["obligation_id"]: o for o in ds.obligations}
        self.alloc_by_obl = defaultdict(list)
        self.alloc_by_pay = defaultdict(list)
        for a in ds.payment_allocations:
            self.alloc_by_obl[a["obligation_id"]].append(a)
            self.alloc_by_pay[a["payment_id"]].append(a)
        # Obligations per company sorted by due date, for window lookups.
        self.by_due = {}
        self.due_keys = {}
        self.no_due = {}
        for cid, obls in self.ix.obligations.items():
            dated = sorted((o for o in obls if o["due_at"] is not None and o["amount_mxn"] is not None),
                           key=lambda o: (o["due_at"], o["obligation_id"]))
            self.by_due[cid] = dated
            self.due_keys[cid] = [o["due_at"] for o in dated]
            self.no_due[cid] = [o for o in obls if o["due_at"] is None and o["amount_mxn"] is not None]
        self.minutes_per_link = minutes_per_link(ds)

    def link_state(self, payment_id: str):
        allocs = self.alloc_by_pay.get(payment_id, [])
        methods = {a["method"] for a in allocs}
        if "AUTO" in methods:
            return "AUTO_LINKED"
        if allocs:
            return "LINKED_MANUALLY"
        return "UNLINKED"


_CACHE: Dict[int, tuple] = {}


def get_context(ds, index: Optional[Index] = None, ctx: Optional[MatchContext] = None) -> MatchContext:
    """Return a cached MatchContext for `ds` (built on first use)."""
    if ctx is not None:
        return ctx
    hit = _CACHE.get(id(ds))
    if hit is not None and hit[0] is ds:
        return hit[1]
    built = MatchContext(ds, index=index)
    if len(_CACHE) >= 4:
        _CACHE.clear()
    _CACHE[id(ds)] = (ds, built)
    return built


def minutes_per_link(ds) -> float:
    """Minutes customers spend per payment linked by hand (sum minutes / sum links)."""
    minutes = sum(m["minutes"] or 0 for m in ds.matching_sessions)
    links = sum(m["payments_linked"] or 0 for m in ds.matching_sessions)
    if links <= 0:
        return DEFAULT_MINUTES_PER_LINK
    return minutes / links


# --------------------------------------------------------------------------- ranking

def _gap_points(gap: Optional[int]):
    """Points for due date proximity. gap = due_at - payment date, in days."""
    if gap is None:
        return 0
    if 0 <= gap <= 14:
        return 20
    if -7 <= gap < 0:
        return 12
    if 14 < gap <= 30:
        return 10
    if -30 <= gap < -7:
        return 5
    return 0


def _gap_text(gaps: List[int]) -> str:
    def one(g):
        if g == 0:
            return "due the day of the payment"
        if g > 0:
            return "due %d day%s after payment" % (g, "" if g == 1 else "s")
        return "due %d day%s before payment" % (-g, "" if g == -1 else "s")
    if not gaps:
        return "no due date"
    lo, hi = min(gaps), max(gaps)
    if lo == hi:
        return one(lo)
    return "due %d to %d days from payment" % (lo, hi)


def _money(d: Decimal) -> str:
    return "MXN {:,.2f}".format(d)


def _open_obligations(payment, ctx: MatchContext, params: MatchParams, mode: str):
    """Obligations the payment could have paid, with their open balance at match time."""
    cid = payment["company_id"]
    created = payment["created_at"]
    day = created.date()
    lo = day - timedelta(days=params.window_days)
    hi = day + timedelta(days=params.window_days)
    keys = ctx.due_keys.get(cid, [])
    dated = ctx.by_due.get(cid, [])
    pool = dated[bisect_left(keys, lo):bisect_right(keys, hi)]
    pool = pool + [o for o in ctx.no_due.get(cid, [])
                   if o["issued_at"] is not None and lo <= o["issued_at"] <= hi]
    pid = payment["payment_id"]
    out = []
    for o in pool:
        if o["issued_at"] is None or o["issued_at"] > day:
            continue  # not known yet when the payment was created
        paid = Decimal(0)
        for a in ctx.alloc_by_obl.get(o["obligation_id"], ()):
            if a["payment_id"] == pid:
                continue  # hide the payment's own links
            if mode == BACKTEST and (a["allocated_at"] is None or a["allocated_at"] > created):
                continue  # not known yet at the payment's creation
            paid += a["allocated_mxn"] or Decimal(0)
        balance = o["amount_mxn"] - paid
        if balance <= 0:
            continue
        out.append((o, balance))
    return out


def _settlement_points(o, payment):
    """Live mode only: what Clara already knows about how the obligation was paid."""
    ch, src, at = o["settled_channel"], o["channel_source"], o["settled_at"]
    if not at or src == "CLARA_PAYMENT":
        # CLARA_PAYMENT is written by a link itself: it says nothing new.
        return 0, None
    created = payment["created_at"]
    if ch == "OUTSIDE":
        return -30, "already marked paid outside BillPay (%s) on %s" % (
            (src or "no source").lower(), at.date())
    pts, notes = 0, []
    if ch == "BILLPAY" and src == "SUPPLIER_RECEIPT":
        pts += 10
        notes.append("supplier receipt shows it was paid from BillPay")
    if abs((at - created).total_seconds()) <= 2 * 86400:
        pts += 5
        notes.append("settled within 2 days of the payment")
    return pts, ", ".join(notes) or None


def rank_payment(payment, ctx: MatchContext, params: MatchParams = DEFAULT_PARAMS,
                 mode: str = LIVE) -> List[dict]:
    """Ranked candidate obligation sets for one payment (best first, at most top_k).

    mode=BACKTEST hides allocations made after the payment's creation and never
    reads settled_at / settled_channel / channel_source.
    """
    amount = payment["amount_mxn"]
    if amount is None or amount <= 0 or payment["created_at"] is None:
        return []
    day = payment["created_at"].date()
    open_obls = _open_obligations(payment, ctx, params, mode)
    cands = []

    def gap(o):
        return (o["due_at"] - day).days if o["due_at"] is not None else None

    by_supplier = defaultdict(list)
    for o, bal in open_obls:
        if bal == amount:
            kind = EXACT if bal == o["amount_mxn"] else REMAINING
            cands.append({"kind": kind, "obls": [o], "matched": bal, "detail": None})
        elif amount < bal and bal == o["amount_mxn"]:
            for frac, label in FRACTIONS:
                if abs(o["amount_mxn"] * frac - amount) <= CENT:
                    cands.append({"kind": PARTIAL, "obls": [o], "matched": amount,
                                  "detail": "%s of invoice %s (%s)" % (
                                      label, o["obligation_id"], _money(o["amount_mxn"]))})
                    break
        if bal < amount and o["supplier_id"]:
            by_supplier[o["supplier_id"]].append((o, bal))

    # COMBO: 2..max_combo obligations of one supplier that add up to the payment.
    for sup in sorted(by_supplier):
        group = sorted(by_supplier[sup], key=lambda t: t[0]["obligation_id"])
        if len(group) < 2:
            continue
        pos = defaultdict(list)
        for i, (o, bal) in enumerate(group):
            pos[bal].append(i)
        n = len(group)
        for i in range(n):
            need = amount - group[i][1]
            for j in pos.get(need, ()):
                if j > i:
                    cands.append({"kind": COMBO, "obls": [group[i][0], group[j][0]],
                                  "matched": amount, "detail": None})
        if params.max_combo >= 3 and n <= params.max_group_for_triples:
            for i in range(n):
                for j in range(i + 1, n):
                    need = amount - group[i][1] - group[j][1]
                    if need <= 0:
                        continue
                    for k in pos.get(need, ()):
                        if k > j:
                            cands.append({"kind": COMBO,
                                          "obls": [group[i][0], group[j][0], group[k][0]],
                                          "matched": amount, "detail": None})

    total = len(cands)
    for c in cands:
        gaps = [g for g in (gap(o) for o in c["obls"]) if g is not None]
        worst = max(gaps, key=abs) if gaps else None
        score = BASE_SCORE[c["kind"]] - (5 if c["kind"] == COMBO and len(c["obls"]) > 2 else 0)
        score += _gap_points(worst)
        parts = []
        if c["kind"] == EXACT:
            parts.append("exact amount")
        elif c["kind"] == REMAINING:
            parts.append("pays the remaining balance of %s after earlier payment(s)"
                         % c["obls"][0]["obligation_id"])
        elif c["kind"] == COMBO:
            parts.append("%d invoices of %s add up to the payment exactly"
                         % (len(c["obls"]), c["obls"][0]["supplier_id"]))
        else:
            parts.append("partial payment: %s" % c["detail"])
        parts.append(_gap_text(gaps))
        if total == 1:
            score += 15
            parts.append("only candidate")
        else:
            parts.append("1 of %d candidates" % total)
        if mode == LIVE:
            for o in c["obls"]:
                pts, note = _settlement_points(o, payment)
                score += pts
                if note:
                    parts.append(note if len(c["obls"]) == 1 else "%s: %s" % (o["obligation_id"], note))
        score = max(0, min(100, score))
        c["score"] = score
        c["abs_gap"] = min((abs(g) for g in gaps), default=999)
        c["reason"] = ", ".join(parts)
        c["ids"] = tuple(sorted(o["obligation_id"] for o in c["obls"]))

    cands.sort(key=lambda c: (-c["score"], c["abs_gap"], KIND_ORDER[c["kind"]], c["ids"]))
    out = []
    for rank, c in enumerate(cands[:params.top_k], start=1):
        sups = sorted({o["supplier_id"] for o in c["obls"]})
        out.append({
            "rank": rank,
            "obligation_ids": list(c["ids"]),
            "supplier_id": ";".join(sups),
            "matched_amount": c["matched"],
            "kind": c["kind"],
            "score": c["score"],
            "confidence": confidence(c["score"], params),
            "reason": c["reason"],
        })
    return out


def confidence(score: float, params: MatchParams = DEFAULT_PARAMS) -> str:
    if score >= params.high_score:
        return HIGH
    if score >= params.medium_score:
        return MEDIUM
    return LOW


# --------------------------------------------------------------------------- live suggestions

def _candidate_payments(ctx: MatchContext, company_id: Optional[str] = None,
                        include_linked: bool = True):
    if company_id is not None:
        pays = ctx.ix.payments.get(company_id, [])
    else:
        pays = ctx.ds.payments
    out = []
    for p in pays:
        if p["status"] != "SETTLED" or p["created_at"] is None:
            continue
        state = ctx.link_state(p["payment_id"])
        if state == "AUTO_LINKED":
            continue
        if state == "LINKED_MANUALLY" and not include_linked:
            continue
        out.append((p, state))
    out.sort(key=lambda t: (t[0]["company_id"], t[0]["created_at"], t[0]["payment_id"]))
    return out


def _row(p, state, ctx, s=None):
    current = sorted(a["obligation_id"] for a in ctx.alloc_by_pay.get(p["payment_id"], []))
    row = {
        "payment_id": p["payment_id"],
        "company_id": p["company_id"],
        "payment_created_at": p["created_at"].strftime("%Y-%m-%d %H:%M:%S"),
        "payment_amount": float(p["amount_mxn"]),
        "payment_origin": p["origin"],
        "payment_provider": p["provider"],
        "batch_id": p["batch_id"] or "",
        "link_status": state,
        "current_link": ";".join(current),
        "rank": None, "obligation_ids": "", "supplier_id": "", "matched_amount": None,
        "kind": "", "confidence": "", "score": None,
        "reason": "no candidate: no open obligation of this company matches the amount "
                  "(exactly, as a same-supplier sum or as a simple share)",
        "agrees_with_current_link": "",
    }
    if s is not None:
        row.update({
            "rank": s["rank"],
            "obligation_ids": ";".join(s["obligation_ids"]),
            "supplier_id": s["supplier_id"],
            "matched_amount": float(s["matched_amount"]),
            "kind": s["kind"],
            "confidence": s["confidence"],
            "score": s["score"],
            "reason": s["reason"],
        })
        if current:
            row["agrees_with_current_link"] = "Y" if s["obligation_ids"] == current else "N"
    return row


def suggest_all(ds, company_id: Optional[str] = None, ctx: Optional[MatchContext] = None,
                index: Optional[Index] = None, params: MatchParams = DEFAULT_PARAMS,
                include_linked: bool = True) -> List[dict]:
    """One row per suggestion (up to top_k per payment), plus one row for each payment
    with no candidate (rank empty). Rows are JSON-serialisable."""
    ctx = get_context(ds, index=index, ctx=ctx)
    if company_id is not None:
        company_id = company_id.strip().upper()
    rows = []
    for p, state in _candidate_payments(ctx, company_id, include_linked):
        ranked = rank_payment(p, ctx, params, LIVE)
        if not ranked:
            rows.append(_row(p, state, ctx))
        for s in ranked:
            rows.append(_row(p, state, ctx, s))
    return rows


def suggest_for_company(ds, company_id: str, ctx: Optional[MatchContext] = None,
                        index: Optional[Index] = None,
                        params: MatchParams = DEFAULT_PARAMS) -> dict:
    """Web view: the company's unlinked / hand-linked payments with their suggestions."""
    ctx = get_context(ds, index=index, ctx=ctx)
    company_id = (company_id or "").strip().upper()
    known = company_id in ctx.ix.companies
    payments = []
    counts = Counter()
    for p, state in _candidate_payments(ctx, company_id, include_linked=True):
        ranked = rank_payment(p, ctx, params, LIVE)
        rows = [_row(p, state, ctx, s) for s in ranked]
        head = _row(p, state, ctx, ranked[0] if ranked else None)
        counts[state] += 1
        if state == "UNLINKED":
            counts["UNLINKED_" + (ranked[0]["confidence"] if ranked else "NONE")] += 1
        payments.append({
            "payment_id": p["payment_id"],
            "created_at": head["payment_created_at"],
            "amount": head["payment_amount"],
            "origin": p["origin"],
            "provider": p["provider"],
            "batch_id": p["batch_id"] or "",
            "link_status": state,
            "current_link": head["current_link"],
            "suggestions": [{k: r[k] for k in ("rank", "obligation_ids", "supplier_id",
                                               "matched_amount", "kind", "confidence",
                                               "score", "reason", "agrees_with_current_link")}
                            for r in rows],
        })
    unlinked_high = counts["UNLINKED_HIGH"]
    return {
        "company_id": company_id,
        "known_company": known,
        "minutes_per_link": round(ctx.minutes_per_link, 1),
        "summary": {
            "unlinked_payments": counts["UNLINKED"],
            "linked_manually": counts["LINKED_MANUALLY"],
            "unlinked_with_high": unlinked_high,
            "unlinked_with_medium": counts["UNLINKED_MEDIUM"],
            "unlinked_with_low": counts["UNLINKED_LOW"],
            "unlinked_without_candidate": counts["UNLINKED_NONE"],
            "est_minutes_saved_if_accepted": round(unlinked_high * ctx.minutes_per_link, 1),
        },
        "payments": payments,
    }


def neutralise(value):
    """Prefix a quote to text cells that a spreadsheet would run as a formula."""
    if isinstance(value, str) and value[:1] in ("=", "+", "-", "@", "\t", "\r"):
        return "'" + value
    return value


def _cell(value):
    if value is None:
        return ""
    if isinstance(value, float):
        return "%.2f" % value
    return value


def write_suggestions(rows: List[dict], path: str) -> None:
    parent = os.path.dirname(path)
    if parent:
        os.makedirs(parent, exist_ok=True)
    with open(path, "w", newline="", encoding="utf-8") as handle:
        writer = csv.DictWriter(handle, fieldnames=SUGGESTION_COLUMNS, lineterminator="\n",
                                extrasaction="ignore")
        writer.writeheader()
        for r in rows:
            out = {}
            for k in SUGGESTION_COLUMNS:
                v = r.get(k)
                out[k] = neutralise(v) if k in TEXT_COLUMNS else _cell(v)
            writer.writerow(out)


# --------------------------------------------------------------------------- backtest

def _truth_kind(payment, truth_obls):
    if len(truth_obls) > 1:
        return "MULTI_INVOICE"
    if sum(o["amount_mxn"] for o in truth_obls) == payment["amount_mxn"]:
        return "SINGLE_EXACT"
    return "PARTIAL"


def _company_num(cid: str) -> int:
    digits = "".join(ch for ch in cid if ch.isdigit())
    return int(digits) if digits else 0


def _replay(ctx: MatchContext, cases, params: MatchParams):
    """Rank each ground-truth case in BACKTEST mode and record the outcome."""
    out = []
    for p, truth, kind in cases:
        ranked = rank_payment(p, ctx, replace(params, top_k=max(3, params.top_k)), BACKTEST)
        sets = [set(r["obligation_ids"]) for r in ranked]
        out.append({
            "payment": p, "kind": kind, "truth": truth,
            "covered": bool(ranked),
            "top1_exact": bool(sets) and sets[0] == truth,
            "top1_hit": bool(sets) and bool(sets[0] & truth),
            "top3_exact": any(s == truth for s in sets[:3]),
            "top_score": ranked[0]["score"] if ranked else None,
            "n_candidates": len(ranked),
        })
    return out


def _metrics(results, params: MatchParams, mpl: float) -> dict:
    n = len(results)
    if n == 0:
        return {"n_payments": 0, "precision_at_1": 0.0, "top1_contains_true": 0.0,
                "recall_at_3": 0.0, "coverage": 0.0, "precision_at_1_when_suggested": 0.0,
                "high_share": 0.0, "high_precision": None, "correct_top1": 0,
                "minutes_saved": 0.0}
    covered = sum(r["covered"] for r in results)
    correct = sum(r["top1_exact"] for r in results)
    high = [r for r in results if r["top_score"] is not None and r["top_score"] >= params.high_score]
    return {
        "n_payments": n,
        "precision_at_1": correct / n,
        "precision_at_1_when_suggested": correct / covered if covered else 0.0,
        "top1_contains_true": sum(r["top1_hit"] for r in results) / n,
        "recall_at_3": sum(r["top3_exact"] for r in results) / n,
        "coverage": covered / n,
        "high_share": len(high) / n,
        "high_precision": (sum(r["top1_exact"] for r in high) / len(high)) if high else None,
        "correct_top1": correct,
        "minutes_saved": correct * mpl,
    }


def _tune(ctx, cases, base: MatchParams, mpl: float):
    """Pick window_days and the HIGH threshold on the tuning half only."""
    best = None
    grid = []
    for window in (7, 14, 21, 30, 45, 60, 90):
        params = replace(base, window_days=window)
        res = _replay(ctx, cases, params)
        m = _metrics(res, params, mpl)
        key = (round(m["precision_at_1"], 4), round(m["coverage"], 4), -window)
        grid.append({"window_days": window, "precision_at_1": m["precision_at_1"],
                     "coverage": m["coverage"]})
        if best is None or key > best[0]:
            best = (key, params, res)
    _, params, res = best
    # Smallest HIGH threshold whose top-1 precision on the tuning half is >= 97%.
    # Floor 75 by design: a partial share or a 3-invoice combo always gets a human look.
    chosen = 100
    for thr in range(100, 74, -5):
        high = [r for r in res if r["top_score"] is not None and r["top_score"] >= thr]
        if not high:
            continue
        if sum(r["top1_exact"] for r in high) / len(high) >= 0.97:
            chosen = thr
        else:
            break
    params = replace(params, high_score=chosen, medium_score=min(params.medium_score, chosen))
    return params, grid


def backtest(ds, ctx: Optional[MatchContext] = None, index: Optional[Index] = None,
             params: MatchParams = DEFAULT_PARAMS, tune: bool = True) -> dict:
    """Replay every SETTLED payment linked only by hand (MANUAL) and score the suggester.

    Ground truth: the set of obligation_ids allocated MANUALLY to the payment.
    Holdout: parameters are tuned on companies with an even numeric id and
    reported on companies with an odd id (and on all, for reference).
    """
    ctx = get_context(ds, index=index, ctx=ctx)
    mpl = ctx.minutes_per_link
    cases = []
    for pid, allocs in ctx.alloc_by_pay.items():
        if any(a["method"] == "AUTO" for a in allocs):
            continue
        p = ctx.payment_by_id.get(pid)
        if p is None or p["status"] != "SETTLED" or p["created_at"] is None or p["amount_mxn"] is None:
            continue
        truth_obls = [ctx.obligation_by_id[a["obligation_id"]] for a in allocs
                      if a["method"] == "MANUAL" and a["obligation_id"] in ctx.obligation_by_id]
        if not truth_obls:
            continue
        truth = {o["obligation_id"] for o in truth_obls}
        cases.append((p, truth, _truth_kind(p, truth_obls)))
    cases.sort(key=lambda c: c[0]["payment_id"])

    tune_cases = [c for c in cases if _company_num(c[0]["company_id"]) % 2 == 0]
    test_cases = [c for c in cases if _company_num(c[0]["company_id"]) % 2 == 1]
    grid = []
    if tune and tune_cases:
        params, grid = _tune(ctx, tune_cases, params, mpl)

    results = _replay(ctx, cases, params)
    overall = _metrics(results, params, mpl)
    tune_ids = {id(c[0]) for c in tune_cases}
    res_tune = [r for r in results if id(r["payment"]) in tune_ids]
    res_test = [r for r in results if id(r["payment"]) not in tune_ids]

    def split(key):
        groups = defaultdict(list)
        for r in results:
            groups[key(r)].append(r)
        return {k: _metrics(v, params, mpl) for k, v in sorted(groups.items())}

    # Months covered by the manual links, to turn minutes into a monthly figure.
    months = {r["payment"]["created_at"].strftime("%Y-%m") for r in results}
    q2 = [r for r in results if "2026-04" <= r["payment"]["created_at"].strftime("%Y-%m") <= "2026-06"]

    # Live view: payments never linked today, and what the suggester would offer.
    live = Counter()
    for p, state in _candidate_payments(ctx, None, include_linked=False):
        ranked = rank_payment(p, ctx, params, LIVE)
        live["n"] += 1
        live[ranked[0]["confidence"] if ranked else "NONE"] += 1

    # How hard is the data? Amounts repeated inside a company make exact matching ambiguous.
    repeated = 0
    for cid, obls in ctx.ix.obligations.items():
        c = Counter(o["amount_mxn"] for o in obls)
        if any(v > 1 for v in c.values()):
            repeated += 1

    result = dict(overall)
    result.update({
        "params": {"window_days": params.window_days, "max_combo": params.max_combo,
                   "high_score": params.high_score, "medium_score": params.medium_score},
        "tuning_grid": grid,
        "holdout": {
            "tune_even_ids": _metrics(res_tune, params, mpl),
            "report_odd_ids": _metrics(res_test, params, mpl),
        },
        "by_origin": split(lambda r: r["payment"]["origin"]),
        "by_provider": split(lambda r: r["payment"]["provider"]),
        "by_kind": split(lambda r: r["kind"]),
        "by_competition": split(lambda r: "only candidate" if r["n_candidates"] <= 1
                                else "2+ candidates"),
        "by_origin_provider": split(lambda r: "%s/%s" % (r["payment"]["origin"], r["payment"]["provider"])),
        "minutes_per_link": mpl,
        "minutes_saved_total": overall["minutes_saved"],
        "hours_saved_total": overall["minutes_saved"] / 60.0,
        "months_in_sample": len(months),
        "q2_2026": _metrics(q2, params, mpl),
        "live_unlinked": dict(live),
        "companies_with_repeated_amounts": repeated,
        "companies": len(ctx.ix.obligations),
    })
    return result


def _pct(x) -> str:
    return "  n/a" if x is None else "%5.1f%%" % (100.0 * x)


def format_backtest(result: dict) -> str:
    lines = []
    p = result.get("params", {})
    lines.append("Match suggester backtest (replay of payments linked by hand)")
    lines.append("=" * 72)
    lines.append("Ground truth: obligations the customer linked MANUALLY. For each payment its own")
    lines.append("links are hidden, only allocations of other payments made before it count, and")
    lines.append("settled_at / settled_channel / channel_source are never read (they are written by")
    lines.append("the manual link itself and would leak the answer).")
    lines.append("Params (tuned on even company ids): window +/-%s days, combos up to %s invoices, "
                 "HIGH >= %s, MEDIUM >= %s" % (p.get("window_days"), p.get("max_combo"),
                                               p.get("high_score"), p.get("medium_score")))
    lines.append("")
    header = "%-26s %6s %7s %7s %7s %7s %7s %7s" % (
        "segment", "n", "P@1", "top1~", "R@3", "cover", "HIGH%", "HIGHok")

    def row(name, m):
        return "%-26s %6d %7s %7s %7s %7s %7s %7s" % (
            name[:26], m["n_payments"], _pct(m["precision_at_1"]), _pct(m["top1_contains_true"]),
            _pct(m["recall_at_3"]), _pct(m["coverage"]), _pct(m["high_share"]),
            _pct(m["high_precision"]))

    lines.append(header)
    lines.append(row("ALL", result))
    lines.append(row("holdout: tune (even ids)", result["holdout"]["tune_even_ids"]))
    lines.append(row("holdout: report (odd ids)", result["holdout"]["report_odd_ids"]))
    lines.append(row("Q2 2026 payments", result["q2_2026"]))
    for title, key in (("by origin", "by_origin"), ("by provider", "by_provider"),
                       ("by kind of link", "by_kind"), ("by competition", "by_competition"),
                       ("by origin/provider", "by_origin_provider")):
        lines.append("-- %s" % title)
        for k, m in result[key].items():
            lines.append(row("  " + k, m))
    lines.append("")
    lines.append("P@1 = top suggestion equals the set the customer linked; top1~ = top suggestion")
    lines.append("contains a true obligation; R@3 = exact set within the top 3; cover = payments")
    lines.append("with any suggestion; HIGH% = share whose top suggestion is HIGH; HIGHok = P@1 of those.")
    lines.append("")
    mpl = result["minutes_per_link"]
    lines.append("Time: %.1f minutes per payment linked by hand (matching_sessions: sum minutes / "
                 "sum payments_linked)." % mpl)
    lines.append("Correct top-1 suggestions: %d -> %.0f minutes (%.0f hours) of hand linking avoided "
                 "over %d months," % (result["correct_top1"], result["minutes_saved_total"],
                                      result["hours_saved_total"], result["months_in_sample"]))
    q2 = result["q2_2026"]
    lines.append("of which Q2 2026: %d payments, %.0f hours (about %.0f hours a month)." % (
        q2["correct_top1"], q2["minutes_saved"] / 60.0, q2["minutes_saved"] / 180.0))
    lines.append("Gross estimate: it assumes accepting a suggestion takes ~0 minutes and that the")
    lines.append("consented companies' minutes per link hold for everyone.")
    live = result.get("live_unlinked", {})
    lines.append("")
    lines.append("Today: %d settled payments have never been linked. Top suggestion: HIGH %d, "
                 "MEDIUM %d, LOW %d, none %d." % (live.get("n", 0), live.get(HIGH, 0),
                                                 live.get(MEDIUM, 0), live.get(LOW, 0),
                                                 live.get("NONE", 0)))
    by_kind = result.get("by_kind", {})
    exact = by_kind.get("SINGLE_EXACT", {}).get("correct_top1", 0)
    stage2 = sum(by_kind.get(k, {}).get("correct_top1", 0) for k in ("MULTI_INVOICE", "PARTIAL"))
    lines.append("Option A stage 1 (one invoice, exact amount) explains %d of %d hand links; stage 2"
                 % (exact, result["n_payments"]))
    lines.append("(several invoices of one supplier, or part of one) explains %d more." % stage2)
    lines.append("")
    lines.append("Limitations:")
    weak = []
    for key in ("by_origin", "by_provider", "by_kind"):
        for k, m in result[key].items():
            if m["n_payments"] >= 10 and m["precision_at_1"] < 0.85:
                weak.append("%s %s (P@1 %s, n=%d)" % (key[3:], k, _pct(m["precision_at_1"]).strip(),
                                                      m["n_payments"]))
    if weak:
        lines.append("- Weaker segments: " + "; ".join(weak) + ".")
    else:
        lines.append("- No segment with 10+ payments falls below 85% P@1.")
    comp = result.get("by_competition", {})
    several = comp.get("2+ candidates", {}).get("n_payments", 0)
    lines.append("- %d of %d replayed payments had more than one candidate, so the ranking among"
                 % (several, result["n_payments"]))
    lines.append("  competing invoices is hardly tested by this packet; the 100% figures measure")
    lines.append("  candidate generation (amount, supplier, dates), not tie-breaking.")
    rep, tot = result.get("companies_with_repeated_amounts", 0), result.get("companies", 0)
    lines.append("- %d of %d companies have two obligations with the same amount. Where amounts are"
                 % (rep, tot))
    lines.append("  unique, an exact-amount match is nearly certain; real books with repeated amounts")
    lines.append("  (rent, retainers) will lean on the due-date tie-break and score lower.")
    lines.append("- Ground truth only covers payments customers bothered to link; payments never")
    lines.append("  linked have no answer to check against.")
    lines.append("- The replay uses the per-transfer amount. For Provider A bulk files that amount")
    lines.append("  arrives in the next-day detail file, so those suggestions appear one day later.")
    lines.append("- Partial payments are only found when the payment is a simple share of the")
    lines.append("  invoice or its exact remaining balance.")
    return "\n".join(lines)
