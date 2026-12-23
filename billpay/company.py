"""Company story: what happened to one company, month by month, from the packet only.

    python3 -m billpay company CMP-10749 --data data

company_data() returns a JSON-serialisable dict (for the web app);
render_company() prints it as a text report. The "what happened" summary is
built from fixed rules, each quoting the numbers it relies on, so it can be
checked line by line. Deterministic, standard library only.
"""
from collections import Counter, defaultdict
from datetime import date, datetime, timedelta
from decimal import Decimal
from typing import List, Optional

from .config import DEFAULT, Config
from .review import (Index, billpay_share, contribution, not_auto_matched_share,
                     retention_state, uncovered_days)

ORIGIN_SHORT = [("SINGLE", "S"), ("INVOICES_MODULE", "I"), ("BULK_FILE", "B"),
                ("BULK_FILE_V2", "V"), ("SCHEDULED", "C")]
LAST_MONTH = "2026-06"


def _month(d) -> str:
    return d.strftime("%Y-%m")


def _months(first: str, last: str) -> List[str]:
    y, m = int(first[:4]), int(first[5:7])
    out = []
    while "%04d-%02d" % (y, m) <= last:
        out.append("%04d-%02d" % (y, m))
        m += 1
        if m == 13:
            y, m = y + 1, 1
    return out


def _f(x, nd=2):
    return None if x is None else round(float(x), nd)


def _pct(num, den):
    return None if not den else round(100.0 * float(num) / float(den), 1)


def _ds(d) -> str:
    if d is None:
        return ""
    if isinstance(d, datetime):
        return d.strftime("%Y-%m-%d %H:%M")
    return d.isoformat()


def _get_index(ds, index, ctx):
    if ctx is not None:
        return ctx.ix
    if index is not None:
        return index
    from .matching import get_context
    return get_context(ds).ix


def company_data(ds, company_id: str, index: Optional[Index] = None, ctx=None,
                 cfg: Config = DEFAULT, with_suggestions: bool = True) -> dict:
    """Everything the company report shows, as plain JSON-serialisable values."""
    cid = (company_id or "").strip().upper()
    ix = _get_index(ds, index, ctx)
    company = ix.companies.get(cid)
    if company is None:
        return {"company_id": cid, "known": False,
                "message": "Company %s not found: it is not in companies.csv (%d companies "
                           "loaded). Ids look like CMP-10001." % (cid or "(empty)", len(ix.companies))}

    payments = sorted(ix.payments.get(cid, []), key=lambda p: (p["created_at"] or datetime.min,
                                                               p["payment_id"]))
    obligations = ix.obligations.get(cid, [])
    economics = {m["month"]: m for m in ix.economics.get(cid, [])}
    sessions = [s for s in ds.matching_sessions if s["company_id"] == cid]
    settled = [p for p in payments if p["status"] == "SETTLED" and p["created_at"] is not None]
    activated = company["activated_at"]

    # ---- profile
    profile = {k: company.get(k) for k in (
        "acquisition_channel", "offer_code", "industry", "state", "employee_band",
        "finance_team_size", "erp_type", "has_own_funds_account", "analytics_consent")}
    profile["activated_at"] = _ds(activated)
    profile["offer_ends_at"] = _ds(company.get("offer_ends_at"))
    profile["credit_line_mxn"] = _f(company.get("credit_line_mxn"))

    state, reasons = retention_state(company, ix, cfg)
    bp = billpay_share(obligations, cfg)
    na = not_auto_matched_share(payments, ix.methods, cfg)
    review = {
        "retention_state": state, "reasons": reasons,
        "billpay_share_3m": _f(bp, 3), "not_auto_matched_share_3m": _f(na, 3),
        "contribution_3m_mxn": _f(contribution(ix.economics.get(cid, []), cfg)),
    }

    coverage = [{"source": r["source"], "period_start": _ds(r["period_start"]),
                 "period_end": _ds(r["period_end"]), "status": r["status"],
                 "reason": r["reason"] or ""}
                for r in sorted(ix.coverage.get(cid, []),
                                key=lambda r: (r["period_start"] or date.min, r["source"]))]

    # ---- month by month
    first_candidates = [_month(activated)] if activated else []
    first_candidates += [_month(p["created_at"]) for p in settled[:1]]
    first_candidates += sorted(economics)[:1]
    first = min(first_candidates) if first_candidates else LAST_MONTH
    months = _months(first, max(LAST_MONTH, first))

    pay_by_m = defaultdict(list)
    for p in payments:
        if p["created_at"] is not None:
            pay_by_m[_month(p["created_at"])].append(p)
    due_by_m = defaultdict(list)
    for o in obligations:
        if o["due_at"] is not None:
            due_by_m[_month(o["due_at"])].append(o)
    sess_by_m = defaultdict(lambda: [0, 0])
    for s in sessions:
        if s["started_at"] is not None:
            sess_by_m[_month(s["started_at"])][0] += s["minutes"] or 0
            sess_by_m[_month(s["started_at"])][1] += s["payments_linked"] or 0

    table = []
    for m in months:
        ps = pay_by_m.get(m, [])
        st = [p for p in ps if p["status"] == "SETTLED"]
        rej = [p for p in ps if p["status"] == "REJECTED"]
        amount = sum((p["amount_mxn"] or Decimal(0) for p in st), Decimal(0))
        credit = sum((p["amount_mxn"] or Decimal(0) for p in st if p["funding"] == "CREDIT_LINE"),
                     Decimal(0))
        not_auto = sum(1 for p in st if "AUTO" not in ix.methods.get(p["payment_id"], ()))
        due = due_by_m.get(m, [])
        due_amt = sum((o["amount_mxn"] or Decimal(0) for o in due), Decimal(0))
        by_ch = Counter()
        for o in due:
            by_ch[o["settled_channel"] or "OPEN"] += o["amount_mxn"] or Decimal(0)
        econ = economics.get(m)
        mins, links = sess_by_m.get(m, (0, 0))
        table.append({
            "month": m,
            "settled": len(st),
            "rejected": len(rej),
            "settled_mxn": _f(amount),
            "origin_mix": {o: sum(1 for p in st if p["origin"] == o)
                           for o, _ in ORIGIN_SHORT if any(p["origin"] == o for p in st)},
            "provider_mix": {pv: sum(1 for p in st if p["provider"] == pv)
                             for pv in sorted({p["provider"] for p in st})},
            "credit_funded_pct": _pct(credit, amount),
            "not_auto_matched_pct": _pct(not_auto, len(st)),
            "obligations_due": len(due),
            "due_mxn": _f(due_amt),
            "due_paid_pct": {ch: _pct(by_ch.get(ch, 0), due_amt)
                             for ch in ("BILLPAY", "OUTSIDE", "UNKNOWN", "OPEN")},
            "contribution_mxn": _f(econ["contribution_mxn"]) if econ else None,
            "support_contacts": econ["support_contacts"] if econ else None,
            "matching_minutes": mins,
            "matching_links": links,
        })

    last_paid = settled[-1] if settled else None
    last = None
    if last_paid is not None:
        last = {"payment_id": last_paid["payment_id"], "created_at": _ds(last_paid["created_at"]),
                "amount_mxn": _f(last_paid["amount_mxn"]), "origin": last_paid["origin"],
                "provider": last_paid["provider"], "funding": last_paid["funding"],
                "days_before_now": (cfg.now - last_paid["created_at"]).days}

    out = {
        "company_id": cid, "known": True, "profile": profile, "review": review,
        "coverage": coverage, "months": table, "last_settled_payment": last,
        "totals": {
            "settled_payments": len(settled),
            "rejected_payments": sum(1 for p in payments if p["status"] == "REJECTED"),
            "obligations": len(obligations),
            "matching_minutes": sum(s["minutes"] or 0 for s in sessions),
            "matching_links": sum(s["payments_linked"] or 0 for s in sessions),
            "support_contacts": sum(m["support_contacts"] or 0 for m in economics.values()),
            "contribution_mxn": _f(sum((m["contribution_mxn"] or Decimal(0)
                                        for m in economics.values()), Decimal(0))),
        },
    }
    out["after_last_payment"] = _after_last(obligations, last_paid)
    if with_suggestions:
        from .matching import get_context, suggest_for_company
        mctx = ctx if ctx is not None else get_context(ds, index=ix)
        sug = suggest_for_company(ds, cid, ctx=mctx)
        out["suggestions"] = sug["summary"]
        out["minutes_per_link"] = sug["minutes_per_link"]
    out["story"] = _story(company, out, settled, obligations, ix, cfg)
    return out


def _after_last(obligations, last_paid) -> dict:
    """Obligations due after the last settled payment, and how they were paid."""
    if last_paid is None:
        cut = date.min
    else:
        cut = last_paid["created_at"].date()
    due = [o for o in obligations if o["due_at"] is not None and o["due_at"] > cut]
    amt = sum((o["amount_mxn"] or Decimal(0) for o in due), Decimal(0))
    by_ch = Counter()
    by_src = Counter()
    for o in due:
        by_ch[o["settled_channel"] or "OPEN"] += o["amount_mxn"] or Decimal(0)
        if o["settled_channel"] == "OUTSIDE":
            by_src[o["channel_source"] or "NO_SOURCE"] += 1
    return {"since": _ds(cut) if last_paid else "", "count": len(due), "amount_mxn": _f(amt),
            "share_pct": {ch: _pct(by_ch.get(ch, 0), amt)
                          for ch in ("BILLPAY", "OUTSIDE", "UNKNOWN", "OPEN")},
            "outside_sources": dict(by_src.most_common())}


def _avg(values):
    values = list(values)
    return sum(values) / len(values) if values else 0.0


def _story(company, data, settled, obligations, ix, cfg) -> List[str]:
    """Plain-English findings, each from one rule."""
    lines = []
    prof, months = data["profile"], data["months"]
    byname = {m["month"]: m for m in months}
    state = data["review"]["retention_state"]
    act = company["activated_at"]
    # Distinct settled payments in rule 2's window: a LAPSED company with any of them did not
    # stop paying, it paid fewer times than rule 2 asks.
    in_window = [p for p in settled if cfg.active_from <= p["created_at"] <= cfg.active_to]
    n_window = len({p["payment_id"] for p in in_window})

    # 1. How it joined.
    channel = {"SALES": "Sales", "SELF_SERVE": "self-serve",
               "ACCOUNTANT": "an accounting firm's referral"}.get(
        prof["acquisition_channel"], prof["acquisition_channel"] or "an unknown channel")
    joined = "Joined %s through %s" % (act.date() if act else "(no activation date)", channel)
    offer_end = company.get("offer_ends_at")
    if prof["offer_code"]:
        joined += " with the entry offer %s (0%% financing for 120 days, ended %s)" % (
            prof["offer_code"], offer_end.date() if offer_end else "?")
    lines.append(joined + ".")

    if not settled:
        lines.append("No settled payment in the packet.")
        return lines

    # 2. Usage around the offer end.
    if offer_end is not None:
        during = [p for p in settled if p["created_at"] <= offer_end]
        after = [p for p in settled if p["created_at"] > offer_end]
        days_during = max(1, (offer_end - (act or settled[0]["created_at"])).days)
        days_after = max(1, (min(cfg.data_end, cfg.now) - offer_end).days)
        r_during = 30.0 * len(during) / days_during
        r_after = 30.0 * len(after) / days_after if offer_end < cfg.data_end else None
        credit_during = _avg(1.0 if p["funding"] == "CREDIT_LINE" else 0.0 for p in during)
        if r_after is not None:
            verb = "fell" if r_after < 0.6 * r_during else ("held" if r_after <= 1.4 * r_during else "grew")
            lines.append("Usage %s after the offer ended on %s: %.1f settled payments a month during "
                         "the offer (%d%% on credit), %.1f a month after."
                         % (verb, offer_end.date(), r_during, round(100 * credit_during), r_after))

    # 3. Shape of usage: peak, recent months, gaps.
    active_months = [m for m in months if m["settled"] > 0]
    peak = max(months, key=lambda m: (m["settled"], m["month"]))
    recent = [byname[m] for m in ("2026-04", "2026-05", "2026-06") if m in byname]
    first3 = months[:3]
    lines.append("Peak month %s with %d settled payment%s; %.1f a month in its first 3 months, "
                 "%.1f a month in Apr-Jun 2026." % (
                     peak["month"], peak["settled"], "" if peak["settled"] == 1 else "s", _avg(m["settled"] for m in first3),
                     _avg(m["settled"] for m in recent)))
    gaps = 0
    seen = False
    for m in months:
        if m["settled"] > 0:
            seen = True
        elif seen and any(x["settled"] > 0 for x in months if x["month"] > m["month"]):
            gaps += 1
    mostly_scheduled = sum(1 for p in settled if p["origin"] == "SCHEDULED") >= 0.5 * len(settled)
    if gaps >= 2 and len(active_months) >= 2 and not mostly_scheduled:
        lines.append("Pays in bursts: %d month(s) without payments between active months "
                     "(seasonal or project-based use)." % gaps)

    last = data["last_settled_payment"]
    lines.append("Last settled payment %s (%d day%s before the cut), %s via %s." % (
        last["created_at"][:10], last["days_before_now"],
        "" if last["days_before_now"] == 1 else "s", last["origin"], last["provider"]))

    # 4. What it pays with BillPay.
    scheduled = sum(1 for p in settled if p["origin"] == "SCHEDULED")
    if scheduled >= 0.5 * len(settled):
        sup = [o for o in obligations if o["obligation_type"] == "SUPPLIER_INVOICE"
               and o["settled_channel"] in ("BILLPAY", "OUTSIDE")]
        sup_amt = sum((o["amount_mxn"] or Decimal(0) for o in sup), Decimal(0))
        out_amt = sum((o["amount_mxn"] or Decimal(0) for o in sup if o["settled_channel"] == "OUTSIDE"),
                      Decimal(0))
        txt = ("Uses BillPay mainly for scheduled RCV/INFONAVIT contributions (%d of %d payments "
               "SCHEDULED)" % (scheduled, len(settled)))
        if sup_amt:
            txt += "; %d%% of the supplier invoices it paid went OUTSIDE BillPay" % round(
                100 * float(out_amt / sup_amt))
        lines.append(txt + ".")

    # 5. Where the money went after the last payment.
    after = data["after_last_payment"]
    if after["count"] >= 3 and last["days_before_now"] >= 45:
        sh = after["share_pct"]
        src = ", ".join("%s %d" % (k.lower().replace("_", " "), v)
                        for k, v in after["outside_sources"].items())
        lines.append("Since then %d obligations (MXN %s) came due: %s%% of the amount paid "
                     "OUTSIDE%s, %s%% channel UNKNOWN, %s%% not known paid, %s%% with BillPay."
                     % (after["count"], "{:,.0f}".format(after["amount_mxn"] or 0),
                        _n(sh["OUTSIDE"]), " (%s)" % src if src else "", _n(sh["UNKNOWN"]),
                        _n(sh["OPEN"]), _n(sh["BILLPAY"])))
        top_src = next(iter(after["outside_sources"]), None)
        how = {"ERP_SYNC": "its ERP reports them paid",
               "SUPPLIER_RECEIPT": "supplier receipts show another paying account",
               "MARKED_PAID_BY_USER": "the customer marks them paid by hand"}.get(top_src, "")
        if state != "ACTIVE" and not n_window and (sh["OUTSIDE"] or 0) >= 40:
            lines.append("-> Obligations keep arriving and are paid through another channel%s: "
                         "it went back to its bank, ERP or accountant rather than stopping paying."
                         % (" (%s)" % how if how else ""))
        elif state != "ACTIVE" and (sh["OPEN"] or 0) + (sh["UNKNOWN"] or 0) >= 60:
            lines.append("-> Obligations keep arriving but Clara cannot see how they were paid.")
    elif last["days_before_now"] >= 45:
        lines.append("Few obligations came due after the last payment (%d): it may simply have "
                     "had nothing to pay." % after["count"])

    # 6. Data coverage.
    gaps_cov = [c for c in data["coverage"] if c["status"] != "COMPLETE"]
    for c in gaps_cov:
        lines.append("Clara's view of its obligations was %s from %s to %s (%s %s): obligations "
                     "in that period may be missing." % (c["status"], c["period_start"],
                                                         c["period_end"], c["source"],
                                                         c["reason"] or "no reason given"))

    # 7. Linking friction.
    def not_auto(ps):
        return sum(1 for p in ps if "AUTO" not in ix.methods.get(p["payment_id"], ()))
    in_q1 = [p for p in settled if "2026-01" <= _month(p["created_at"]) <= "2026-03"]
    in_q2 = [p for p in settled if "2026-04" <= _month(p["created_at"]) <= "2026-06"]
    s1 = not_auto(in_q1) / len(in_q1) if in_q1 else None
    s2 = not_auto(in_q2) / len(in_q2) if in_q2 else None
    if s2 is not None and len(in_q2) >= 3 and (s2 >= 0.20 or (s1 is not None and s2 - s1 >= 0.10)):
        txt = "Linking friction: %d of %d payments in Apr-Jun 2026 were not linked automatically (%d%%" % (
            not_auto(in_q2), len(in_q2), round(100 * s2))
        if s1 is not None:
            txt += ", vs %d%% in Jan-Mar" % round(100 * s1)
        lines.append(txt + ").")
    if last["days_before_now"] >= 45 and not n_window:
        tail_months = sorted({_month(p["created_at"]) for p in settled})[-3:]
        tail = [p for p in settled if _month(p["created_at"]) in tail_months]
        if len(tail) >= 3 and not_auto(tail) / len(tail) >= 0.20:
            lines.append("Before it stopped: %d of %d payments in its last %d active months were "
                         "not linked automatically (linking friction may have pushed it away)."
                         % (not_auto(tail), len(tail), len(tail_months)))
    t = data["totals"]
    if t["matching_links"]:
        lines.append("Spent %d minutes in the matching screen to link %d payment%s by hand "
                     "(%.0f min per payment)." % (t["matching_minutes"], t["matching_links"],
                                                  "" if t["matching_links"] == 1 else "s",
                                                  t["matching_minutes"] / t["matching_links"]))
    per_file = {}
    for p in settled:
        if p["batch_id"]:
            per_file.setdefault(("Q1" if "2026-01" <= _month(p["created_at"]) <= "2026-03" else
                                 "Q2" if "2026-04" <= _month(p["created_at"]) <= "2026-06" else "x"),
                                Counter())[p["batch_id"]] += 1
    if "Q1" in per_file and "Q2" in per_file:
        a = _avg(per_file["Q1"].values())
        b = _avg(per_file["Q2"].values())
        if b >= 1.25 * a:
            lines.append("Bulk files are getting bigger: %.1f payments per file in Q1 2026, %.1f in Q2."
                         % (a, b))
    sug = data.get("suggestions")
    if sug and sug["unlinked_payments"]:
        lines.append("%d settled payment(s) are still unlinked; the suggester has a HIGH-confidence "
                     "match for %d of them." % (sug["unlinked_payments"], sug["unlinked_with_high"]))

    # 8. Conclusion by state.
    concl = {
        "ACTIVE": "Still active at the cut.",
        "IMMATURE": "Too new to judge (activated on or after 8 Jan 2026).",
        "INSUFFICIENT_DATA": "Cannot be judged: Clara did not see all its obligations in Apr-Jun 2026.",
        "NOT_DUE": "Not lost: it had obligations due in fewer than two of Apr-Jun 2026.",
        "LAPSED": "Lapsed: obligations were due in Apr-Jun 2026 and it made no settled payment "
                  "since 1 May.",
    }
    if state == "LAPSED" and n_window:
        last_w = max(p["created_at"] for p in in_window)
        concl["LAPSED"] = (
            "Lapsed only under the %d-payment rule: %d settled payment since 1 May (last on %s%s), "
            "so it has not stopped paying; under Annex 1 it would be ACTIVE." % (
                max(1, cfg.active_min_payments), n_window, last_w.date(),
                ", bimonthly RCV/INFONAVIT" if all(p["origin"] == "SCHEDULED" for p in settled) else ""))
    lines.append("State %s. %s" % (state, concl.get(state, "")))
    return lines


def _n(x):
    return "0" if x is None else ("%.0f" % x)


# --------------------------------------------------------------------------- text

def _mix(d: dict, short) -> str:
    return " ".join("%s%d" % (short.get(k, k[:1]), v) for k, v in d.items() if v) or "-"


def render_company(ds, company_id: str, index: Optional[Index] = None, ctx=None,
                   cfg: Config = DEFAULT) -> str:
    d = company_data(ds, company_id, index=index, ctx=ctx, cfg=cfg)
    if not d["known"]:
        return d["message"]
    p, r = d["profile"], d["review"]
    L = []
    L.append("%s  |  %s" % (d["company_id"], r["retention_state"]))
    L.append("=" * 78)
    L.append("Activated %s via %s%s" % (p["activated_at"], p["acquisition_channel"],
                                        ("; offer %s ended %s" % (p["offer_code"], p["offer_ends_at"]))
                                        if p["offer_code"] else "; no entry offer"))
    L.append("%s, %s | %s employees | finance team %s | ERP %s" % (
        p["industry"], p["state"], p["employee_band"], p["finance_team_size"], p["erp_type"]))
    L.append("Own-funds account %s | credit line MXN {:,.2f} | analytics consent %s".format(
        p["credit_line_mxn"] or 0) % (p["has_own_funds_account"], p["analytics_consent"]))
    L.append("")
    L.append("Review (Annex 1): billpay_share_3m %s | not_auto_matched_share_3m %s | "
             "contribution_3m MXN %s" % (_share(r["billpay_share_3m"]),
                                          _share(r["not_auto_matched_share_3m"]),
                                          _amt(r["contribution_3m_mxn"])))
    for reason in r["reasons"]:
        L.append("  - " + reason)
    L.append("")
    L.append("What happened")
    for line in d["story"]:
        L.append("  * " + line)
    L.append("")
    L.append("Data coverage")
    for c in d["coverage"]:
        L.append("  %-8s %s to %s  %s %s" % (c["source"], c["period_start"], c["period_end"],
                                             c["status"], c["reason"]))
    L.append("")
    L.append("Month by month (payments by created_at; obligations by due_at)")
    hdr = ("%-7s %4s %3s %-14s %-9s %5s %6s %4s %4s %4s %4s %4s %10s %3s %8s" % (
        "month", "paid", "rej", "origin", "provider", "cred%", "noAut%", "due",
        "BP%", "OUT%", "UNK%", "OPN%", "contrib", "sup", "match"))
    L.append(hdr)
    short_o = dict(ORIGIN_SHORT)
    short_p = {"PROV_A": "A", "PROV_B": "B"}
    for m in d["months"]:
        sh = m["due_paid_pct"]
        L.append("%-7s %4d %3d %-14s %-9s %5s %6s %4d %4s %4s %4s %4s %10s %3s %8s" % (
            m["month"], m["settled"], m["rejected"], _mix(m["origin_mix"], short_o)[:14],
            _mix(m["provider_mix"], short_p)[:9], _s(m["credit_funded_pct"], 0),
            _s(m["not_auto_matched_pct"], 0), m["obligations_due"],
            _s(sh["BILLPAY"], 0), _s(sh["OUTSIDE"], 0), _s(sh["UNKNOWN"], 0), _s(sh["OPEN"], 0),
            _s(m["contribution_mxn"], 0), _s(m["support_contacts"], 0),
            ("%d/%d" % (m["matching_minutes"], m["matching_links"])) if m["matching_links"] or m["matching_minutes"] else "-"))
    L.append("origin: S single, I invoices inbox, B bulk file, V bulk file V2, C scheduled. "
             "BP/OUT/UNK/OPN: share of the")
    L.append("amount due that month paid with BillPay, outside, channel unknown, not known paid. "
             "match: minutes/links.")
    t = d["totals"]
    L.append("")
    L.append("Totals: %d settled, %d rejected, %d obligations, %d support contacts, contribution "
             "MXN %s, matching %d min / %d links." % (
                 t["settled_payments"], t["rejected_payments"], t["obligations"],
                 t["support_contacts"], _amt(t["contribution_mxn"]), t["matching_minutes"],
                 t["matching_links"]))
    last = d["last_settled_payment"]
    if last:
        L.append("Last settled payment: %s on %s, MXN %s, %s, %s, %s." % (
            last["payment_id"], last["created_at"], _amt(last["amount_mxn"]), last["origin"],
            last["provider"], last["funding"]))
    sug = d.get("suggestions")
    if sug:
        L.append("Unlinked settled payments: %d (suggestions HIGH %d, MEDIUM %d, LOW %d, none %d)."
                 % (sug["unlinked_payments"], sug["unlinked_with_high"], sug["unlinked_with_medium"],
                    sug["unlinked_with_low"], sug["unlinked_without_candidate"]))
    return "\n".join(L)


def _share(x) -> str:
    return "-" if x is None else "%.3f" % x


def _amt(x) -> str:
    return "-" if x is None else "{:,.2f}".format(x)


def _s(x, nd=None) -> str:
    if x is None:
        return "-"
    if nd == 0:
        return "%.0f" % x
    if isinstance(x, float):
        return "{:,.2f}".format(x) if abs(x) >= 1000 else ("%.3f" % x if abs(x) < 1 else "%.2f" % x)
    return str(x)
