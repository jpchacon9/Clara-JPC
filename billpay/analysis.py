"""The numbers behind the memo, computed from the packet and nothing else.

    python3 -m billpay analysis --data data --out out

writes
    out/analysis.json   every number the memo cites, under a stable key, each with
                        a one-line "how" that says how it was computed
    out/analysis.md     the same results as a readable report
    out/interviews.md   what the data shows for each of the twelve interviews

The web app also calls two small functions:
    retention_curves(ds) -> {"dashboard", "corrected", "pooled", "series", "note", ...}
    key_findings(ds)     -> [{"title", "number", "detail"}, ...]

Everything is deterministic and uses only the standard library. The investment
model (section "investment") is the only place with assumptions that are not in
the data; each one is written next to its value and marked as an assumption.

Definitions used throughout (also in docs/analysis.md):
* matured: activated before 8 Jan 2026 (retention_state != IMMATURE). 900 companies.
* segment: "offer" = offer_code FIN0_120; otherwise "mid" = finance_team_size >= 3,
  "small" = finance_team_size <= 2.
* lapse rate = LAPSED / matured companies of the group.
* link class of a settled payment:
    AUTO_CREATE   AUTO link made within 5 minutes of created_at (invoice picked in the
                  inbox or single screen, scheduled, or bulk row with UUID). In the data
                  these links land 5-90 seconds after creation.
    AUTO_MATCHER  AUTO link made later (the matcher at provider confirmation; 10 minutes
                  to 4 hours after creation in the data)
    MANUAL        only MANUAL links (the customer linked it in the matching screen)
    NEVER         no allocation row
  "not auto" (the Annex 1 column) = MANUAL + NEVER.
* workflow in the first N days after activation: "single-led" if >= 50% of settled
  payments are SINGLE; else "bulk-led" if >= 30% are BULK_FILE/BULK_FILE_V2; else
  "inbox-led" if >= 50% are INVOICES_MODULE/SCHEDULED; else "mixed".
"""
import json
import os
import statistics
from collections import Counter, defaultdict
from datetime import date, datetime, timedelta
from decimal import Decimal
from typing import Dict, List, Optional

from .config import DEFAULT
from .io import Dataset
from .review import STATES, Index, review

# ---------------------------------------------------------------- constants

NOW = DEFAULT.now
DATA_END = DEFAULT.data_end
MATURE_BEFORE = DEFAULT.immature_from
OFFER = "FIN0_120"
ENG_WEEK_MXN = 28000            # Annex 7
SPEI_FEE = 9.0                  # Annex 4
FIN_FEE = 0.02                  # Annex 4
COST_OF_FUNDS = 0.005           # Annex 4
PROVIDER_COST = {"PROV_A": 3.0, "PROV_B": 3.5}
CREATE_LINK_SECONDS = 300       # AUTO within 5 min of creation = linked at creation
LAST12 = ["2025-%02d" % m for m in range(7, 13)] + ["2026-%02d" % m for m in range(1, 7)]

INTERVIEWS = [
    ("E01", "CMP-10749", "2026-06-08", "No payments since March",
     "Finance manager, healthcare, 51-250. 'At first we paid a lot through BillPay. Over time the "
     "accountant preferred that we go back to the bank portal, and we did.'"),
    ("E02", "CMP-10041", "2026-06-09", "No payments for months",
     "Controller, manufacturing, 251+. 'The financing was useful. But Clara payments did not show "
     "up linked to the invoices in our ERP and we had to key them by hand. With our volume it "
     "does not work. It was not the price.'"),
    ("E03", "CMP-10659", "2026-06-09", "No payments since February",
     "Owner, healthcare, 11-50. 'We came for the no-fee financing promotion. When it ended it made "
     "no sense: for normal payments I use my bank, which does not charge. And a fintech no longer "
     "charges for transfers.'"),
    ("E04", "CMP-10888", "2026-06-10", "No payments since April",
     "Administrator, logistics, 11-50. 'I used it little, for an invoice a month. I stopped "
     "needing it.'"),
    ("E05", "CMP-10076", "2026-06-11", "No payments for months",
     "Owner, retail, 1-10. 'It was expensive for how little we used it, and the new accountant "
     "prefers to do everything from the bank.'"),
    ("E06", "CMP-10088", "2026-06-12", "Pays every month",
     "AP lead, food and beverage, 251+. 'We continue, but this quarter close got complicated. We "
     "now put more payments in each bulk file and end up linking payments by hand. If it goes on "
     "we will review it with the director.'"),
    ("E07", "CMP-10048", "2026-06-15", "Pays every month",
     "Controller, education, 51-250. 'We uploaded the layout as the accountant asked from the "
     "start and close gives us no problems. We would like to pay at 60 days without asking for a "
     "higher line.'"),
    ("E08", "CMP-10818", "2026-06-16", "Pays every month",
     "Owner, healthcare, 11-50. 'I pay four or five suppliers a month, almost always one by one. "
     "Having the card and the payments in one place is useful.'"),
    ("E09", "CMP-10062", "2026-06-17", "Pays every two months",
     "Office manager, manufacturing, 11-50. 'Here we only pay RCV and INFONAVIT, every two "
     "months. The accountant pays suppliers from the bank.'"),
    ("E10", "CMP-10392", "2026-06-18", "No payments since January",
     "Administrator, construction, 11-50. 'We work by project: with a project we pay a lot, "
     "without one nothing. We are between projects now.'"),
    ("E11", "CMP-10701", "2026-06-19", "Pays from time to time",
     "Administrator, education, 11-50. 'We are a school. We buy heavily before each school year "
     "and pay little the rest of the year.'"),
    ("E12", "CMP-10019", "2026-06-22", "No payments since February",
     "Owner, manufacturing, 1-10. 'We changed accounting firm in April and I think the SAT "
     "connection was lost. I do not know if they reconnected it. The firm makes the payments "
     "now.'"),
]


# ---------------------------------------------------------------- small helpers

def _f(x) -> float:
    return float(x) if x is not None else 0.0


def _r(x, nd=3):
    if x is None:
        return None
    return round(float(x), nd)


def _div(a, b):
    return (a / b) if (b and a is not None) else None


def _median(xs):
    xs = [x for x in xs if x is not None]
    return statistics.median(xs) if xs else None


def _mean(xs):
    xs = [x for x in xs if x is not None]
    return statistics.mean(xs) if xs else None


def _month(dt) -> str:
    return dt.strftime("%Y-%m")


def _quarter(dt) -> str:
    return "%dQ%d" % (dt.year, (dt.month - 1) // 3 + 1)


def _pct(x, nd=1):
    return "n/a" if x is None else ("%." + str(nd) + "f%%") % (100 * x)


def _mxn(x):
    if x is None:
        return "n/a"
    x = float(x)
    if abs(x) >= 1e6:
        return "MXN %.2fM" % (x / 1e6)
    if abs(x) >= 1e4:
        return "MXN %.0fk" % (x / 1e3)
    if abs(x) >= 1e3:
        return "MXN %.1fk" % (x / 1e3)
    return "MXN %.0f" % x


# ---------------------------------------------------------------- context

class Ctx:
    """Everything derived from the dataset, built once per dataset."""

    def __init__(self, ds: Dataset):
        self.ds = ds
        self.ix = Index(ds)
        self.rows = review(ds)
        self.R = {r.company_id: r for r in self.rows}
        self.C = self.ix.companies
        self.ids = list(self.C.keys())
        self.settled = {}
        for cid in self.ids:
            ps = [p for p in self.ix.payments.get(cid, [])
                  if p["status"] == "SETTLED" and p["created_at"] is not None]
            ps.sort(key=lambda p: p["created_at"])
            self.settled[cid] = ps
        self.alloc = defaultdict(list)
        for a in ds.payment_allocations:
            self.alloc[a["payment_id"]].append(a)
        self.link = {}
        for cid in self.ids:
            for p in self.settled[cid]:
                self.link[p["payment_id"]] = self._link_class(p)
        self.econ = defaultdict(dict)
        for m in ds.monthly_economics:
            self.econ[m["company_id"]][m["month"]] = m
        self.matured = [c for c in self.ids if self.R[c].retention_state != "IMMATURE"]
        # Distinct settled payments created in rule 2's window (1 May - 5 Jul 2026).
        self.paid_in_window = {
            c: len({p["payment_id"] for p in self.settled[c]
                    if DEFAULT.active_from <= p["created_at"] <= DEFAULT.active_to})
            for c in self.ids}

    def _link_class(self, p):
        al = self.alloc.get(p["payment_id"], [])
        if not al:
            return "NEVER"
        autos = [a for a in al if a["method"] == "AUTO" and a["allocated_at"] is not None]
        if autos:
            lag = min((a["allocated_at"] - p["created_at"]).total_seconds() for a in autos)
            return "AUTO_CREATE" if lag <= CREATE_LINK_SECONDS else "AUTO_MATCHER"
        if any(a["method"] == "AUTO" for a in al):
            return "AUTO_CREATE"
        return "MANUAL"

    def act(self, c):
        return self.C[c]["activated_at"]

    def is_offer(self, c):
        return self.C[c]["offer_code"] == OFFER

    def team(self, c):
        return self.C[c]["finance_team_size"] or 0

    def seg(self, c):
        if self.is_offer(c):
            return "offer"
        return "mid" if self.team(c) >= 3 else "small"

    def state(self, c):
        return self.R[c].retention_state

    def lapsed(self, c):
        return self.state(c) == "LAPSED"

    def lapsed_by_threshold(self, c):
        """LAPSED only because rule 2 asks for more than one payment: it did pay since 1 May
        (fewer times than required). Its outcome is not a known exit, so the churn analyses
        (friction, price, lost contribution, risk labels) leave it out."""
        return self.state(c) == "LAPSED" and self.paid_in_window[c] > 0

    def exited(self, c):
        """LAPSED with no settled payment since 1 May: the exits under Annex 1's definition."""
        return self.state(c) == "LAPSED" and self.paid_in_window[c] == 0

    def last_payment(self, c):
        ps = self.settled[c]
        return ps[-1]["created_at"] if ps else None

    def window(self, c, start, end):
        return [p for p in self.settled[c] if start <= p["created_at"] < end]

    def feats(self, c, start, end):
        ps = self.window(c, start, end)
        n = len(ps)
        if not n:
            return None
        lc = Counter(self.link[p["payment_id"]] for p in ps)
        org = Counter(p["origin"] for p in ps)
        bulk = [p for p in ps if p["origin"] in ("BULK_FILE", "BULK_FILE_V2")]
        batches = {p["batch_id"] for p in bulk if p["batch_id"]}
        return {
            "n": n,
            "not_auto": (lc["MANUAL"] + lc["NEVER"]) / n,
            "unreferenced": 1 - lc["AUTO_CREATE"] / n,
            "inbox": (org["INVOICES_MODULE"] + org["SCHEDULED"]) / n,
            "bulk": len(bulk) / n,
            "single": org["SINGLE"] / n,
            "prov_a": sum(p["provider"] == "PROV_A" for p in ps) / n,
            "prov_a_bulk": sum(p["provider"] == "PROV_A" and p["origin"] == "BULK_FILE"
                               for p in ps) / n,
            "bulk_unref": (sum(self.link[p["payment_id"]] != "AUTO_CREATE" for p in bulk)
                           / len(bulk)) if bulk else None,
            "per_file": (len(bulk) / len(batches)) if batches else None,
            "own_funds": sum(p["funding"] == "OWN_FUNDS" for p in ps) / n,
        }

    def first(self, c, days):
        a = self.act(c)
        return self.feats(c, a, a + timedelta(days=days))

    @staticmethod
    def workflow(f):
        if f is None:
            return "none"
        if f["single"] >= 0.5:
            return "single-led"
        if f["bulk"] >= 0.3:
            return "bulk-led"
        if f["inbox"] >= 0.5:
            return "inbox-led"
        return "mixed"

    def lapse_stats(self, cs):
        cs = list(cs)
        cnt = Counter(self.state(c) for c in cs)
        return {"n": len(cs), "states": {s: cnt.get(s, 0) for s in STATES if cnt.get(s, 0)},
                "lapsed": cnt.get("LAPSED", 0),
                "lapse_rate": _r(_div(cnt.get("LAPSED", 0), len(cs)))}


_CACHE = {}


def _ctx(ds: Dataset) -> Ctx:
    key = id(ds)
    hit = _CACHE.get(key)
    if hit is not None and hit[0] is ds:
        return hit[1]
    ctx = Ctx(ds)
    _CACHE.clear()
    _CACHE[key] = (ds, ctx)
    return ctx


class Out:
    """Collects metrics: key -> {value, unit, how}."""

    def __init__(self):
        self.metrics = {}
        self.tables = {}

    def put(self, key, value, how, unit=None):
        if isinstance(value, Decimal):
            value = float(value)
        if isinstance(value, float):
            value = round(value, 4)
        item = {"value": value, "how": how}
        if unit:
            item["unit"] = unit
        self.metrics[key] = item
        return value

    def v(self, key):
        item = self.metrics.get(key)
        return item["value"] if item else None


# ---------------------------------------------------------------- 1. dashboard

def _period(ctx, c, dt):
    return (dt - ctx.act(c)).days // 30 + 1


def _completed(ctx, c, per):
    return ctx.act(c) + timedelta(days=30 * per) <= DATA_END + timedelta(seconds=1)


def _section_dashboard(ctx: Ctx, o: Out):
    ds = ctx.ds
    cohorts = defaultdict(list)
    for c in ctx.ids:
        if ctx.act(c) is not None:
            cohorts[_month(ctx.act(c))].append(c)
    paid = {c: {_period(ctx, c, p["created_at"]) for p in ctx.settled[c]} for c in ctx.ids
            if ctx.act(c) is not None}
    match = total = 0
    for r in ds.dashboard_snapshot:
        cs = cohorts.get(r["cohort_month"], [])
        per = r["tenure_period"]
        if per is None:
            continue
        n = sum(1 for c in cs if per in paid[c])
        total += 1
        match += int(n == r["companies_with_payment"])
    o.put("dashboard.cells_reproduced", match,
          "cells of dashboard_snapshot.csv whose companies_with_payment we reproduce exactly "
          "(cohort = activation month; period = (created_at - activated_at).days // 30 + 1; "
          "settled payments)")
    o.put("dashboard.cells_total", total, "rows in dashboard_snapshot.csv")

    mat = ctx.matured
    inactive = [c for c in mat if not any(p["created_at"] >= DATA_END - timedelta(days=30)
                                          for p in ctx.settled[c])]
    o.put("dashboard.matured_companies", len(mat),
          "companies activated before 8 Jan 2026 (older than six months at the cut; "
          "retention_state != IMMATURE)")
    o.put("dashboard.inactive_30d", len(inactive),
          "matured companies with no settled payment created in the last 30 days of data "
          "(after 5 Jun 2026 23:59:59), the dashboard's 'inactive'")
    o.put("dashboard.inactive_share", _div(len(inactive), len(mat)),
          "dashboard.inactive_30d / dashboard.matured_companies", "share")
    br = Counter(ctx.state(c) for c in inactive)
    for s in ("ACTIVE", "NOT_DUE", "INSUFFICIENT_DATA", "LAPSED"):
        o.put("dashboard.inactive_by_state.%s" % s, br.get(s, 0),
              "dashboard-inactive companies whose Annex 1 retention_state is %s" % s)
    sched_only = [c for c in inactive if ctx.state(c) == "ACTIVE" and ctx.settled[c]
                  and all(p["origin"] == "SCHEDULED" for p in ctx.settled[c])]
    o.put("dashboard.inactive_active_scheduled_only", len(sched_only),
          "of the dashboard-inactive but ACTIVE companies: those whose every settled payment is "
          "SCHEDULED (bimonthly RCV/INFONAVIT, due the 17th of odd months)")
    gaps = []
    for c in inactive:
        if ctx.state(c) != "ACTIVE":
            continue
        ts = [p["created_at"] for p in ctx.settled[c]]
        if len(ts) > 2:
            gaps.append(_median([(b - a).days for a, b in zip(ts, ts[1:])]))
    o.put("dashboard.inactive_active_median_gap_days", _median(gaps),
          "median over those ACTIVE-but-inactive companies of each company's median days between "
          "settled payments", "days")

    # Rule 2 asks for a minimum number of settled payments since 1 May (config.active_min_payments).
    # With two, a company that paid exactly once is not ACTIVE: say who they are.
    once = [c for c in mat if ctx.state(c) != "ACTIVE" and ctx.paid_in_window[c] == 1]
    o.put("rule2.min_payments", DEFAULT.active_min_payments,
          "settled payments since 1 May that rule 2 asks for (Annex 1: 1)")
    o.put("rule2.paid_once_not_active", len(once),
          "matured companies with exactly one settled payment created 1 May - 5 Jul that are not "
          "ACTIVE because rule 2 asks for more than one (0 under Annex 1's one-payment rule)")
    once_lapsed = [c for c in once if ctx.state(c) == "LAPSED"]
    o.put("rule2.paid_once_lapsed", len(once_lapsed),
          "of those, companies whose retention_state is LAPSED")
    o.put("rule2.paid_once_lapsed_scheduled_only",
          sum(1 for c in once_lapsed if all(p["origin"] == "SCHEDULED" for p in ctx.settled[c])),
          "of those LAPSED, companies whose every settled payment is SCHEDULED (bimonthly "
          "RCV/INFONAVIT: paid mid-May, next due mid-July, after the cut)")
    inactive_set = set(inactive)
    o.put("dashboard.lapsed_paid_last_30d",
          sum(1 for c in mat if ctx.state(c) == "LAPSED" and c not in inactive_set),
          "LAPSED companies that did pay in the last 30 days (only once since 1 May), so they are "
          "not in the dashboard's 'inactive'")

    allst = Counter(ctx.state(c) for c in ctx.ids)
    for s in STATES:
        o.put("states.%s" % s, allst.get(s, 0), "companies with retention_state %s (rules 1-5)" % s)
    o.put("states.lapse_rate_matured", _div(allst.get("LAPSED", 0), len(mat)),
          "LAPSED / matured companies: the real lapse rate", "share")
    by_threshold = [c for c in mat if ctx.lapsed_by_threshold(c)]
    exits = [c for c in mat if ctx.exited(c)]
    o.put("states.lapsed_by_threshold", len(by_threshold),
          "LAPSED companies that paid since 1 May, fewer times than rule 2 asks "
          "(0 under Annex 1's one-payment rule)")
    o.put("states.lapsed_by_threshold_scheduled_only",
          sum(1 for c in by_threshold if all(p["origin"] == "SCHEDULED" for p in ctx.settled[c])),
          "of those, companies that only pay the bimonthly RCV/INFONAVIT (every payment SCHEDULED)")
    o.put("states.exits", len(exits),
          "LAPSED companies with no settled payment since 1 May: the exits the churn analyses use")
    o.put("states.exit_rate_matured", _div(len(exits), len(mat)),
          "states.exits / matured companies", "share")

    ins = [c for c in ctx.ids if ctx.state(c) == "INSUFFICIENT_DATA"]
    bad = [x for c in ins for x in ctx.ix.coverage.get(c, []) if x["status"] != "COMPLETE"]
    reasons = Counter("%s/%s" % (x["status"], x["reason"]) for x in bad)
    o.tables["insufficient_data_reasons"] = dict(reasons)
    o.tables["insufficient_data_gap_start_month"] = dict(sorted(
        Counter(_month(x["period_start"]) for x in bad if x["period_start"]).items()))
    o.put("insufficient.auth_revoked", reasons.get("DISCONNECTED/AUTH_REVOKED", 0),
          "INSUFFICIENT_DATA companies' coverage rows DISCONNECTED with reason AUTH_REVOKED")
    o.put("insufficient.auth_expired", reasons.get("DISCONNECTED/AUTH_EXPIRED", 0),
          "INSUFFICIENT_DATA companies' coverage rows DISCONNECTED with reason AUTH_EXPIRED")
    nd = [c for c in ctx.ids if ctx.state(c) == "NOT_DUE"]
    o.tables["not_due_by_industry"] = dict(Counter(ctx.C[c]["industry"] for c in nd).most_common())


# ---------------------------------------------------------------- 2. retention curves

def _curve(ctx, pop, fn, maxp=17, min_n=20):
    out = {}
    for per in range(1, maxp + 1):
        el = [c for c in pop if _completed(ctx, c, per)]
        if len(el) < min_n:
            break
        out[per] = round(100.0 * sum(1 for c in el if fn(c, per)) / len(el), 1)
    return out


def _curves(ctx: Ctx):
    ds = ctx.ds
    dash = defaultdict(dict)
    pooled_num = defaultdict(int)
    pooled_den = defaultdict(int)
    for r in ds.dashboard_snapshot:
        if r["tenure_period"] is None or r["retention_pct"] is None:
            continue
        dash[r["cohort_month"]][r["tenure_period"]] = float(r["retention_pct"])
        pooled_num[r["tenure_period"]] += r["companies_with_payment"] or 0
        pooled_den[r["tenure_period"]] += r["cohort_size"] or 0
    dash_pooled = {p: round(100.0 * pooled_num[p] / pooled_den[p], 1)
                   for p in sorted(pooled_den) if pooled_den[p]}

    paid = {c: {_period(ctx, c, p["created_at"]) for p in ctx.settled[c]} for c in ctx.ids}
    due = {}
    for c in ctx.ids:
        a = ctx.act(c).date()
        due[c] = {(o["due_at"] - a).days // 30 + 1 for o in ctx.ix.obligations.get(c, [])
                  if o["due_at"] is not None}

    def d30(c, p):
        return p in paid[c]

    def d60(c, p):
        return p in paid[c] or (p - 1) in paid[c]

    def dnd(c, p):
        return p in paid[c] or p not in due[c]

    groups = {
        "offer": [c for c in ctx.ids if ctx.is_offer(c)],
        "no_offer": [c for c in ctx.ids if not ctx.is_offer(c)],
        "no_offer_small": [c for c in ctx.ids if ctx.seg(c) == "small"],
        "no_offer_mid": [c for c in ctx.ids if ctx.seg(c) == "mid"],
        "sep_dec_2025_accountant": [c for c in ctx.ids if not ctx.is_offer(c)
                                    and date(2025, 9, 1) <= ctx.act(c).date() <= date(2025, 12, 31)],
    }
    pooled = {"dashboard_average_30d": dash_pooled}
    for g, pop in groups.items():
        pooled["%s_30d" % g] = _curve(ctx, pop, d30)
        pooled["%s_60d" % g] = _curve(ctx, pop, d60)
        pooled["%s_paid_or_not_due" % g] = _curve(ctx, pop, dnd)

    corrected = {}
    cohorts = defaultdict(list)
    for c in ctx.ids:
        cohorts[(_month(ctx.act(c)), "offer" if ctx.is_offer(c) else "no offer")].append(c)
    for (cm, kind), pop in sorted(cohorts.items()):
        cur = _curve(ctx, pop, d60, maxp=18, min_n=5)
        # keep a period only when every company of the group has completed it (as the dashboard)
        cur = {p: v for p, v in cur.items() if all(_completed(ctx, c, p) for c in pop)}
        if cur:
            corrected["%s %s" % (cm, kind)] = cur

    newest_cohort_per_period = {}
    for r in ds.dashboard_snapshot:
        p = r["tenure_period"]
        newest_cohort_per_period[p] = max(newest_cohort_per_period.get(p, ""), r["cohort_month"])

    series = [
        {"name": "Dashboard: all cohorts, paid in 30-day period", "kind": "dashboard",
         "points": [[p, v] for p, v in sorted(dash_pooled.items())]},
        {"name": "FIN0_120 offer cohorts, paid in last 60 days", "kind": "corrected",
         "points": [[p, v] for p, v in sorted(pooled["offer_60d"].items())]},
        {"name": "No offer, finance team <= 2, paid in last 60 days", "kind": "corrected",
         "points": [[p, v] for p, v in sorted(pooled["no_offer_small_60d"].items())]},
        {"name": "No offer, finance team >= 3, paid in last 60 days", "kind": "corrected",
         "points": [[p, v] for p, v in sorted(pooled["no_offer_mid_60d"].items())]},
    ]
    return {
        "dashboard": {k: dict(sorted(v.items())) for k, v in sorted(dash.items())},
        "corrected": corrected,
        "pooled": pooled,
        "series": series,
        "newest_cohort_in_dashboard_period": newest_cohort_per_period,
        "definitions": {
            "dashboard": "dashboard_snapshot.csv as is: share of the activation-month cohort with "
                         "a settled payment in 30-day period p (period 1 = days 0-29). The "
                         "'dashboard_average_30d' series pools every cohort that has completed "
                         "period p, so each period averages a different set of cohorts.",
            "corrected": "Keys are '<activation month> offer' and '<activation month> no offer' "
                         "(FIN0_120 companies split from the rest of their cohort). A company counts "
                         "as retained in period p if it has a settled payment in period p or p-1 "
                         "(a 60-day window), so bimonthly payers (RCV/INFONAVIT on odd months, "
                         "suppliers every two months) are not counted as lost every other period. "
                         "Periods are shown only when every company in the group has completed them.",
            "pooled": "Same definitions pooled across cohorts by group: offer, no_offer, "
                      "no_offer_small (team <= 2), no_offer_mid (team >= 3), "
                      "sep_dec_2025_accountant (activated Sep-Dec 2025 but not eligible for the "
                      "offer). '_30d' = dashboard definition, '_60d' = 60-day window, "
                      "'_paid_or_not_due' = paid in period p OR no obligation due in period p. "
                      "A pooled period is shown when at least 20 companies have completed it.",
        },
        "note": "Dashed: the dashboard. Solid: offer and non-offer companies separated, retained = "
                "a settled payment in the last 60 days. The month-5 drop is the FIN0_120 offer "
                "ending at day 120; non-offer companies do not drop at month 5.",
    }


def retention_curves(ds: Dataset) -> dict:
    """{"dashboard": {cohort: {period: pct}}, "corrected": {"<cohort> offer|no offer": {period: pct}},
    "pooled": {...}, "series": [...], "definitions": {...}, "note": str}"""
    return _curves(_ctx(ds))


def _section_curves(ctx: Ctx, o: Out):
    cur = _curves(ctx)
    pl = cur["pooled"]
    o.tables["retention_pooled"] = pl
    for g in ("offer", "no_offer", "no_offer_mid", "no_offer_small", "sep_dec_2025_accountant"):
        for p in (4, 5, 6):
            for d in ("30d", "60d"):
                v = pl.get("%s_%s" % (g, d), {}).get(p)
                if v is not None:
                    o.put("curves.%s.%s.p%d" % (g, d, p), v,
                          "pooled retention %% of %s companies in 30-day period %d, definition %s "
                          "(see retention_curves definitions)" % (g, p, d), "pct")
    dp = pl["dashboard_average_30d"]
    for p in (4, 5, 6):
        if p in dp:
            o.put("curves.dashboard_avg.p%d" % p, dp[p],
                  "dashboard pooled over cohorts that completed period %d" % p, "pct")
    no = pl.get("no_offer_30d", {})
    odd = [v for p, v in no.items() if p >= 7 and p % 2 == 1]
    even = [v for p, v in no.items() if p >= 7 and p % 2 == 0]
    o.put("curves.no_offer_30d.odd_minus_even_p7plus", (_mean(odd) or 0) - (_mean(even) or 0),
          "non-offer pooled 30-day curve, periods >= 7: mean of odd periods minus mean of even "
          "periods (the sawtooth)", "pct points")
    no60 = pl.get("no_offer_60d", {})
    odd60 = [v for p, v in no60.items() if p >= 7 and p % 2 == 1]
    even60 = [v for p, v in no60.items() if p >= 7 and p % 2 == 0]
    o.put("curves.no_offer_60d.odd_minus_even_p7plus", (_mean(odd60) or 0) - (_mean(even60) or 0),
          "same with the 60-day window: the sawtooth disappears", "pct points")
    return cur


# ---------------------------------------------------------------- 3. offer

def _section_offer(ctx: Ctx, o: Out):
    off = [c for c in ctx.ids if ctx.is_offer(c)]
    mat = ctx.matured
    non = [c for c in mat if not ctx.is_offer(c)]
    if not off:
        return
    so = ctx.lapse_stats([c for c in off if c in set(mat)])
    sn = ctx.lapse_stats(non)
    o.put("offer.n", len(off), "companies with offer_code FIN0_120")
    o.put("offer.lapse_rate", so["lapse_rate"], "LAPSED / matured FIN0_120 companies", "share")
    o.put("no_offer.lapse_rate", sn["lapse_rate"], "LAPSED / matured non-offer companies", "share")
    o.put("offer.lapsed", so["lapsed"], "FIN0_120 companies that are LAPSED")
    o.put("offer.share_of_all_lapsed", _div(so["lapsed"], o.v("states.LAPSED")),
          "offer.lapsed / all LAPSED", "share")
    o.put("offer.days_activation_to_offer_end",
          _median([(ctx.C[c]["offer_ends_at"] - ctx.act(c)).days for c in off
                   if ctx.C[c]["offer_ends_at"]]),
          "median days between activated_at and offer_ends_at", "days")
    lap = [c for c in off if ctx.lapsed(c)]
    days = [(ctx.last_payment(c) - ctx.act(c)).days for c in lap if ctx.last_payment(c)]
    o.put("offer.lapsed_last_payment_day_median", _median(days),
          "median days from activation to last settled payment, LAPSED offer companies", "days")
    o.put("offer.lapsed_last_payment_within_125d", _div(sum(d <= 125 for d in days), len(days)),
          "share of LAPSED offer companies whose last settled payment is within 125 days of "
          "activation (offer ends at day 120)", "share")

    def profile(pop, key, label):
        o.put("%s.team1_share" % key, _div(sum(ctx.team(c) == 1 for c in pop), len(pop)),
              "share of %s with finance_team_size = 1" % label, "share")
        o.put("%s.own_funds_account_share" % key,
              _div(sum(ctx.C[c]["has_own_funds_account"] == "Y" for c in pop), len(pop)),
              "share of %s with has_own_funds_account = Y" % label, "share")
        o.put("%s.credit_line_median" % key,
              _median([_f(ctx.C[c]["credit_line_mxn"]) for c in pop]),
              "median credit_line_mxn of %s" % label, "MXN")
        vols = []
        cnt = Counter()
        for c in pop:
            ps = ctx.window(c, ctx.act(c), ctx.act(c) + timedelta(days=120))
            vols.append(sum(_f(p["amount_mxn"]) for p in ps))
            for p in ps:
                cnt[p["funding"]] += 1
                cnt["amt_" + p["funding"]] += _f(p["amount_mxn"])
        o.put("%s.first120_volume_median" % key, _median(vols),
              "median settled amount in the first 120 days after activation, %s" % label, "MXN")
        o.put("%s.first120_credit_share_count" % key,
              _div(cnt["CREDIT_LINE"], cnt["CREDIT_LINE"] + cnt["OWN_FUNDS"]),
              "share of settled payments in the first 120 days funded by CREDIT_LINE (by count), "
              "%s" % label, "share")
        o.put("%s.first120_credit_share_amount" % key,
              _div(cnt["amt_CREDIT_LINE"], cnt["amt_CREDIT_LINE"] + cnt["amt_OWN_FUNDS"]),
              "same, by amount, %s" % label, "share")

    profile(off, "offer", "FIN0_120 companies")
    profile(non, "no_offer_matured", "matured non-offer companies")

    for t, lab in ((1, "team1"), (2, "team2")):
        pop = [c for c in off if c in set(mat) and ctx.team(c) == t]
        st = ctx.lapse_stats(pop)
        o.put("offer.%s.n" % lab, st["n"], "matured offer companies with finance_team_size = %d" % t)
        o.put("offer.%s.lapse_rate" % lab, st["lapse_rate"],
              "lapse rate of matured offer companies with finance_team_size = %d" % t, "share")
    pop = [c for c in off if ctx.team(c) >= 3]
    o.put("offer.team3plus.lapse_rate", ctx.lapse_stats(pop)["lapse_rate"],
          "lapse rate of offer companies with finance_team_size >= 3", "share")
    for of, lab in (("Y", "own_funds_Y"), ("N", "own_funds_N")):
        pop = [c for c in off if ctx.C[c]["has_own_funds_account"] == of]
        o.put("offer.%s.lapse_rate" % lab, ctx.lapse_stats(pop)["lapse_rate"],
              "lapse rate of offer companies with has_own_funds_account = %s" % of, "share")
    o.put("offer.lapsed_team1_share",
          _div(sum(ctx.team(c) == 1 for c in lap), len(lap)),
          "share of LAPSED offer companies with finance_team_size = 1", "share")

    # Finance's figures
    n = 0
    amt = 0.0
    for c in off:
        end = ctx.C[c]["offer_ends_at"]
        for p in ctx.settled[c]:
            if end and p["funding"] == "CREDIT_LINE" and p["created_at"] < end:
                n += 1
                amt += _f(p["amount_mxn"])
    o.put("offer.free_financed_payments", n,
          "settled CREDIT_LINE payments of offer companies created before offer_ends_at")
    o.put("offer.free_financed_mxn", amt, "their amount", "MXN")
    o.put("offer.forgone_financing_fees", amt * FIN_FEE, "free_financed_mxn x 2% (Annex 4)", "MXN")
    o.put("offer.cost_of_funds_free_period", amt * COST_OF_FUNDS,
          "free_financed_mxn x 0.5% (Annex 4)", "MXN")
    during = after = 0.0
    after_months = 0
    for c in off:
        endm = _month(ctx.C[c]["offer_ends_at"]) if ctx.C[c]["offer_ends_at"] else None
        for mo, m in ctx.econ.get(c, {}).items():
            if endm and mo <= endm:
                during += _f(m["contribution_mxn"])
            else:
                after += _f(m["contribution_mxn"])
                after_months += 1
    o.put("offer.contribution_during_offer_months", during,
          "sum of contribution_mxn of offer companies for months up to and including the month "
          "their offer ended", "MXN")
    o.put("offer.contribution_after_offer_months", after,
          "sum of contribution_mxn of offer companies for months after the offer-end month, to "
          "June 2026", "MXN")
    o.put("offer.contribution_per_company_month_after", _div(after, after_months),
          "offer.contribution_after_offer_months / company-months after the offer (all offer "
          "companies, lapsed included)", "MXN")
    o.put("offer.list_price_contribution_during_per_company",
          _div(during + amt * FIN_FEE, len(off)),
          "(contribution during offer months + forgone 2% fees) / offer companies: what an offer "
          "company would have contributed in its first months at list price", "MXN")
    o.put("offer.forgone_fee_per_company", _div(amt * FIN_FEE, len(off)),
          "offer.forgone_financing_fees / offer companies", "MXN")

    # Accountant channel in the same months (not eligible)
    acc = [c for c in non if date(2025, 9, 1) <= ctx.act(c).date() <= date(2025, 12, 31)]
    early = [c for c in non if ctx.act(c).date() < date(2025, 9, 1)]
    o.put("offer.sep_dec_accountant.n", len(acc),
          "matured non-offer companies activated Sep-Dec 2025 (ACCOUNTANT channel, not eligible)")
    o.put("offer.sep_dec_accountant.lapse_rate", ctx.lapse_stats(acc)["lapse_rate"],
          "their lapse rate", "share")
    o.put("no_offer.before_sep2025.lapse_rate", ctx.lapse_stats(early)["lapse_rate"],
          "lapse rate of non-offer companies activated before 1 Sep 2025", "share")
    # activation lift during the offer (Sales + self-serve only)
    def per_month(d0, d1, chans):
        months = (d1.year - d0.year) * 12 + d1.month - d0.month
        n = sum(1 for c in ctx.ids if d0 <= ctx.act(c).date() < d1
                and ctx.C[c]["acquisition_channel"] in chans)
        return _div(n, months)
    ss = ("SALES", "SELF_SERVE")
    before = per_month(date(2025, 1, 1), date(2025, 9, 1), ss)
    during_m = per_month(date(2025, 9, 1), date(2026, 1, 1), ss)
    after_m = per_month(date(2026, 1, 1), date(2026, 7, 1), ss)
    o.put("offer.sales_selfserve_activations_per_month_before", before,
          "Sales + self-serve activations per month, Jan-Aug 2025", "companies/month")
    o.put("offer.sales_selfserve_activations_per_month_during", during_m,
          "Sales + self-serve activations per month, Sep-Dec 2025 (all took the offer)",
          "companies/month")
    o.put("offer.sales_selfserve_activations_per_month_2026", after_m,
          "Sales + self-serve activations per month, Jan-Jun 2026", "companies/month")
    o.put("offer.incremental_share_of_takers",
          _div((during_m or 0) - (before or 0), during_m),
          "(during - before) / during: share of offer takers that look incremental", "share")


# ---------------------------------------------------------------- 4. linking and mid-size

def _section_linking(ctx: Ctx, o: Out):
    g = defaultdict(Counter)
    for c in ctx.ids:
        for p in ctx.settled[c]:
            g[(p["origin"], p["provider"])][ctx.link[p["payment_id"]]] += 1
    tab = []
    for (org, prov), cnt in sorted(g.items()):
        n = sum(cnt.values())
        unref = n - cnt["AUTO_CREATE"]
        row = {"origin": org, "provider": prov, "settled": n}
        for k in ("AUTO_CREATE", "AUTO_MATCHER", "MANUAL", "NEVER"):
            row[k.lower() + "_share"] = _r(cnt[k] / n)
        row["not_auto_share"] = _r((cnt["MANUAL"] + cnt["NEVER"]) / n)
        row["matcher_success_on_unreferenced"] = _r(_div(cnt["AUTO_MATCHER"], unref))
        tab.append(row)
    o.tables["link_mix_by_origin_provider"] = tab
    for row in tab:
        key = "link.%s.%s" % (row["origin"], row["provider"])
        o.put(key + ".not_auto_share", row["not_auto_share"],
              "share of settled %s payments via %s with no AUTO allocation (MANUAL or never)"
              % (row["origin"], row["provider"]), "share")
        o.put(key + ".linked_at_creation_share", row["auto_create_share"],
              "share AUTO-linked within 5 minutes of creation (invoice picked / UUID in file)",
              "share")
    # matcher success by provider, all unreferenced SINGLE + BULK_FILE
    for prov in ("PROV_A", "PROV_B"):
        unref = matched = 0
        for c in ctx.ids:
            for p in ctx.settled[c]:
                if p["provider"] != prov or p["origin"] not in ("SINGLE", "BULK_FILE"):
                    continue
                lc = ctx.link[p["payment_id"]]
                if lc != "AUTO_CREATE":
                    unref += 1
                    matched += lc == "AUTO_MATCHER"
        o.put("link.matcher_success.%s" % prov, _div(matched, unref),
              "SINGLE + BULK_FILE payments via %s not linked at creation: share the matcher "
              "linked at provider confirmation" % prov, "share")
    # lag of AUTO links
    lags = defaultdict(list)
    pid = {}
    for c in ctx.ids:
        for p in ctx.settled[c]:
            pid[p["payment_id"]] = p
    for a in ctx.ds.payment_allocations:
        p = pid.get(a["payment_id"])
        if p is None or a["allocated_at"] is None:
            continue
        lags[a["method"]].append((a["allocated_at"] - p["created_at"]).total_seconds())
    create_lags = [x for x in lags["AUTO"] if x <= CREATE_LINK_SECONDS]
    matcher_lags = [x for x in lags["AUTO"] if x > CREATE_LINK_SECONDS]
    o.put("link.auto_at_creation_max_seconds", max(create_lags) if create_lags else None,
          "largest lag (allocated_at - created_at) among AUTO links within 5 minutes", "seconds")
    o.put("link.auto_matcher_min_seconds", min(matcher_lags) if matcher_lags else None,
          "smallest lag among AUTO links after 5 minutes (the matcher)", "seconds")
    o.put("link.manual_lag_median_days", _div(_median(lags["MANUAL"]), 86400),
          "median days from payment creation to a MANUAL link", "days")
    v2 = [p for c in ctx.ids for p in ctx.settled[c] if p["origin"] == "BULK_FILE_V2"]
    o.put("link.bulk_file_v2.n", len(v2), "settled BULK_FILE_V2 payments (new template, June 2026)")
    o.put("link.bulk_file_v2.not_auto_share",
          _div(sum(ctx.link[p["payment_id"]] in ("MANUAL", "NEVER") for p in v2), len(v2)),
          "their not-auto share", "share")
    bf = [p for c in ctx.ids for p in ctx.settled[c] if p["origin"] == "BULK_FILE"]
    o.put("link.bulk_file.not_auto_share",
          _div(sum(ctx.link[p["payment_id"]] in ("MANUAL", "NEVER") for p in bf), len(bf)),
          "not-auto share of all settled BULK_FILE payments", "share")

    # bulk file size and not-auto
    sizes = Counter(p["batch_id"] for c in ctx.ids for p in ctx.settled[c]
                    if p["origin"] == "BULK_FILE" and p["batch_id"])
    byq = defaultdict(lambda: [0, set()])
    by_size = defaultdict(lambda: [0, 0])
    for c in ctx.ids:
        for p in ctx.settled[c]:
            if p["origin"] != "BULK_FILE" or not p["batch_id"]:
                continue
            q = _quarter(p["created_at"])
            byq[q][0] += 1
            byq[q][1].add(p["batch_id"])
            s = min(sizes[p["batch_id"]], 6)
            by_size[s][0] += 1
            by_size[s][1] += ctx.link[p["payment_id"]] in ("MANUAL", "NEVER")
    o.tables["bulk_payments_per_file_by_quarter"] = {
        q: _r(v[0] / len(v[1]), 2) for q, v in sorted(byq.items()) if v[1]}
    o.tables["bulk_not_auto_by_file_size"] = {
        ("%d+" % s if s == 6 else str(s)): {"payments": v[0], "not_auto_share": _r(v[1] / v[0])}
        for s, v in sorted(by_size.items()) if v[0]}
    q = o.tables["bulk_payments_per_file_by_quarter"]
    if q:
        ks = sorted(q)
        o.put("link.bulk_payments_per_file.first_quarter", q[ks[0]],
              "settled BULK_FILE payments per bulk file in %s" % ks[0], "payments/file")
        o.put("link.bulk_payments_per_file.last_quarter", q[ks[-1]],
              "settled BULK_FILE payments per bulk file in %s" % ks[-1], "payments/file")

    # quarterly trend of bulk not-auto by provider
    tr = defaultdict(Counter)
    for c in ctx.ids:
        for p in ctx.settled[c]:
            if p["origin"] == "BULK_FILE":
                k = (_quarter(p["created_at"]), p["provider"])
                tr[k]["n"] += 1
                tr[k]["na"] += ctx.link[p["payment_id"]] in ("MANUAL", "NEVER")
    o.tables["bulk_not_auto_by_quarter_provider"] = {
        "%s %s" % k: _r(v["na"] / v["n"]) for k, v in sorted(tr.items()) if v["n"]}

    # matching sessions
    ms = ctx.ds.matching_sessions
    mins = sum(m["minutes"] or 0 for m in ms)
    linked = sum(m["payments_linked"] or 0 for m in ms)
    o.put("sessions.n", len(ms), "rows of matching_sessions.csv (one per company-day, consent only, "
          "since 15 Jan 2026)")
    o.put("sessions.minutes", mins, "sum of minutes", "minutes")
    o.put("sessions.payments_linked", linked, "sum of payments_linked")
    o.put("sessions.minutes_per_payment", _div(mins, linked), "minutes / payments_linked", "minutes")
    me = [m for m in ms if m["started_at"] and (m["started_at"].day >= 25 or m["started_at"].day <= 4)]
    o.put("sessions.month_end_share", _div(len(me), len(ms)),
          "share of sessions started on day 25 to day 4 (month-end close; ~46% of calendar days)",
          "share")
    o.put("sessions.companies", len({m["company_id"] for m in ms}),
          "distinct companies with a matching session")
    q2man = {a["payment_id"] for a in ctx.ds.payment_allocations if a["method"] == "MANUAL"
             and a["allocated_at"] and datetime(2026, 4, 1) <= a["allocated_at"] < datetime(2026, 7, 1)}
    o.put("sessions.manual_links_q2_2026_all", len(q2man),
          "payments linked MANUAL in Apr-Jun 2026, all companies (consent or not)")
    o.put("sessions.customer_hours_q2_2026_est",
          len(q2man) * (_div(mins, linked) or 0) / 60.0,
          "manual_links_q2_2026_all x minutes_per_payment / 60: customer time spent linking in "
          "one quarter (estimate; minutes measured only for consenting companies)", "hours")


def _section_mid(ctx: Ctx, o: Out):
    mat = ctx.matured
    segs = {s: [c for c in mat if ctx.seg(c) == s] for s in ("offer", "mid", "small")}
    mid = segs["mid"]
    for s, cs in segs.items():
        st = ctx.lapse_stats(cs)
        o.put("seg.%s.lapse_rate" % s, st["lapse_rate"], "LAPSED / matured %s companies" % s, "share")
    by_team = {}
    for t in sorted({ctx.team(c) for c in mat if not ctx.is_offer(c)}):
        st = ctx.lapse_stats([c for c in mat if not ctx.is_offer(c) and ctx.team(c) == t])
        by_team[str(t)] = {"n": st["n"], "lapse_rate": st["lapse_rate"]}
    o.tables["no_offer_lapse_by_finance_team_size"] = by_team
    by_band = {}
    for b in sorted({ctx.C[c]["employee_band"] for c in mat}):
        st = ctx.lapse_stats([c for c in mat if not ctx.is_offer(c) and ctx.C[c]["employee_band"] == b])
        by_band[b] = {"n": st["n"], "lapse_rate": st["lapse_rate"]}
    o.tables["no_offer_lapse_by_employee_band"] = by_band
    for col in ("erp_type", "has_own_funds_account", "acquisition_channel"):
        t = {}
        for v in sorted({ctx.C[c][col] for c in mid}):
            st = ctx.lapse_stats([c for c in mid if ctx.C[c][col] == v])
            t[v] = {"n": st["n"], "lapse_rate": st["lapse_rate"]}
        o.tables["mid_lapse_by_%s" % col] = t
    for v in ("DESKTOP_ERP", "CLOUD_ERP", "SPREADSHEET"):
        if v in o.tables["mid_lapse_by_erp_type"]:
            o.put("mid.erp.%s.lapse_rate" % v, o.tables["mid_lapse_by_erp_type"][v]["lapse_rate"],
                  "lapse rate of matured mid companies with erp_type %s" % v, "share")
    for v in ("Y", "N"):
        if v in o.tables["mid_lapse_by_has_own_funds_account"]:
            o.put("mid.own_funds_%s.lapse_rate" % v,
                  o.tables["mid_lapse_by_has_own_funds_account"][v]["lapse_rate"],
                  "lapse rate of matured mid companies with has_own_funds_account = %s" % v, "share")

    f90 = {c: ctx.first(c, 90) for c in mat}
    f30 = {c: ctx.first(c, 30) for c in mat}

    def bucket_rate(pop, pred):
        cs = [c for c in pop if f90[c] is not None and pred(f90[c])]
        return len(cs), _r(_div(sum(ctx.lapsed(c) for c in cs), len(cs)))

    rules = [
        ("not_auto_lt10", "first-90-day not-auto share < 10%", lambda f: f["not_auto"] < 0.10),
        ("not_auto_10_20", "first-90-day not-auto share 10-20%",
         lambda f: 0.10 <= f["not_auto"] <= 0.20),
        ("not_auto_gt20", "first-90-day not-auto share > 20%", lambda f: f["not_auto"] > 0.20),
        ("inbox_lt30", "first-90-day invoices-inbox+scheduled share < 30%", lambda f: f["inbox"] < 0.30),
        ("inbox_ge30", "first-90-day invoices-inbox+scheduled share >= 30%", lambda f: f["inbox"] >= 0.30),
        ("prov_a_bulk_ge20", "first-90-day share of payments that are PROV_A bulk >= 20%",
         lambda f: f["prov_a_bulk"] >= 0.20),
        ("prov_a_bulk_lt20", "first-90-day share of payments that are PROV_A bulk < 20%",
         lambda f: f["prov_a_bulk"] < 0.20),
        ("bulk_unref_ge50", "bulk payments without UUID (not linked at creation) >= 50%",
         lambda f: f["bulk_unref"] is not None and f["bulk_unref"] >= 0.5),
        ("bulk_unref_lt50", "bulk payments without UUID < 50%",
         lambda f: f["bulk_unref"] is not None and f["bulk_unref"] < 0.5),
    ]
    tab = {}
    for s, pop in segs.items():
        tab[s] = {}
        for key, label, pred in rules:
            n, rate = bucket_rate(pop, pred)
            tab[s][key] = {"label": label, "n": n, "lapse_rate": rate}
    o.tables["first90_usage_vs_lapse"] = tab
    for key, label, _ in rules:
        o.put("mid.first90.%s.lapse_rate" % key, tab["mid"][key]["lapse_rate"],
              "lapse rate of matured mid companies with %s" % label, "share")
        o.put("mid.first90.%s.n" % key, tab["mid"][key]["n"],
              "matured mid companies with %s" % label)

    wf = {}
    for s, pop in segs.items():
        wf[s] = {}
        for days, fx in (("first30", f30), ("first90", f90)):
            g = defaultdict(list)
            for c in pop:
                g[Ctx.workflow(fx[c])].append(c)
            wf[s][days] = {k: {"n": len(cs), "lapse_rate": _r(_div(sum(ctx.lapsed(c) for c in cs), len(cs)))}
                           for k, cs in sorted(g.items())}
    o.tables["workflow_vs_lapse"] = wf
    for s in ("mid", "small", "offer"):
        for days in ("first30", "first90"):
            for k in ("single-led", "bulk-led"):
                d = wf[s][days].get(k)
                if d:
                    o.put("%s.%s.%s.lapse_rate" % (s, days, k.replace("-", "_")), d["lapse_rate"],
                          "lapse rate of matured %s companies whose %s workflow is %s "
                          "(see module docstring)" % (s, days.replace("first", "first "), k), "share")
                    o.put("%s.%s.%s.n" % (s, days, k.replace("-", "_")), d["n"],
                          "matured %s companies whose %s workflow is %s" % (s, days, k))
    # among mid companies that were bulk-led in their first 90 days: UUID in the file or not
    bl = [c for c in mid if Ctx.workflow(f90[c]) == "bulk-led" and f90[c]["bulk_unref"] is not None]
    for key, pred, lab in (("uuid_mostly", lambda f: f["bulk_unref"] < 0.5, "< 50%"),
                           ("uuid_rarely", lambda f: f["bulk_unref"] >= 0.5, ">= 50%")):
        cs = [c for c in bl if pred(f90[c])]
        o.put("mid.bulk_led.%s.n" % key, len(cs),
              "bulk-led mid companies (first 90 days) with %s of bulk payments not linked at "
              "creation (no UUID)" % lab)
        o.put("mid.bulk_led.%s.lapse_rate" % key, ctx.lapse_stats(cs)["lapse_rate"],
              "their lapse rate", "share")
    ge20 = [c for c in mid if f90[c] is not None and f90[c]["not_auto"] >= 0.20]
    o.put("mid.first90.not_auto_ge20.n", len(ge20), "matured mid companies with first-90-day not-auto >= 20%")
    o.put("mid.first90.not_auto_ge20.lapse_rate", ctx.lapse_stats(ge20)["lapse_rate"],
          "their lapse rate", "share")
    lapmid = [c for c in mid if ctx.lapsed(c)]
    sl = [c for c in lapmid if Ctx.workflow(f90[c]) == "single-led"]
    o.put("mid.lapsed_single_led_share", _div(len(sl), len(lapmid)),
          "share of LAPSED mid companies that were single-led in their first 90 days", "share")
    days = [(ctx.last_payment(c) - ctx.act(c)).days for c in lapmid if ctx.last_payment(c)]
    o.put("mid.lapsed_last_payment_day_median", _median(days),
          "median days from activation to last settled payment, LAPSED mid companies", "days")

    # payment mix of lapsed vs active mid in first 90 days
    def mix(cs):
        org = Counter()
        lc = Counter()
        bulk = Counter()
        for c in cs:
            for p in ctx.window(c, ctx.act(c), ctx.act(c) + timedelta(days=90)):
                org[p["origin"]] += 1
                lc[ctx.link[p["payment_id"]]] += 1
                if p["origin"] == "BULK_FILE":
                    bulk[ctx.link[p["payment_id"]]] += 1
        n = sum(org.values()) or 1
        nb = sum(bulk.values()) or 1
        return {"payments": sum(org.values()),
                "origin_share": {k: _r(v / n) for k, v in org.most_common()},
                "link_share": {k: _r(v / n) for k, v in lc.most_common()},
                "bulk_linked_at_creation_share": _r(bulk["AUTO_CREATE"] / nb)}
    o.tables["mid_first90_mix"] = {"LAPSED": mix(lapmid),
                                   "ACTIVE": mix([c for c in mid if ctx.state(c) == "ACTIVE"])}
    m = o.tables["mid_first90_mix"]
    o.put("mid.first90.lapsed.single_share", m["LAPSED"]["origin_share"].get("SINGLE"),
          "share of first-90-day settled payments that are SINGLE, LAPSED mid companies", "share")
    o.put("mid.first90.active.single_share", m["ACTIVE"]["origin_share"].get("SINGLE"),
          "same for ACTIVE mid companies", "share")
    o.put("mid.first90.lapsed.bulk_uuid_share", m["LAPSED"]["bulk_linked_at_creation_share"],
          "share of first-90-day BULK_FILE payments linked at creation (UUID in file), LAPSED mid",
          "share")
    o.put("mid.first90.active.bulk_uuid_share", m["ACTIVE"]["bulk_linked_at_creation_share"],
          "same for ACTIVE mid", "share")

    # rising not-auto: survivors past day 150
    surv = [c for c in mid if any((p["created_at"] - ctx.act(c)).days > 150 for p in ctx.settled[c])]
    rising, flat = [], []
    for c in surv:
        a = ctx.act(c)
        f1 = ctx.feats(c, a, a + timedelta(days=90))
        f2 = ctx.feats(c, a + timedelta(days=90), a + timedelta(days=180))
        if f1 is None or f2 is None:
            continue
        (rising if f2["not_auto"] > f1["not_auto"] + 0.05 else flat).append(c)
    o.put("mid.survivors150.n", len(surv), "mid companies with a settled payment after day 150")
    o.put("mid.survivors150.lapse_rate", ctx.lapse_stats(surv)["lapse_rate"],
          "share of them now LAPSED", "share")
    o.put("mid.survivors150.rising.n", len(rising),
          "survivors whose not-auto share in days 90-180 exceeds days 0-90 by > 5 points")
    o.put("mid.survivors150.rising.lapse_rate", ctx.lapse_stats(rising)["lapse_rate"],
          "lapse rate of those with rising not-auto", "share")
    o.put("mid.survivors150.flat.lapse_rate", ctx.lapse_stats(flat)["lapse_rate"],
          "lapse rate of those without", "share")
    longl = [c for c in lapmid if (ctx.last_payment(c) - ctx.act(c)).days > 150]
    up = 0
    for c in longl:
        a = ctx.act(c)
        last = ctx.last_payment(c)
        f1 = ctx.feats(c, a, a + timedelta(days=90))
        f2 = ctx.feats(c, last - timedelta(days=90), last + timedelta(seconds=1))
        if f1 and f2 and f2["not_auto"] > f1["not_auto"]:
            up += 1
    o.put("mid.long_lived_lapsers.n", len(longl), "LAPSED mid companies that paid for more than 150 days")
    o.put("mid.long_lived_lapsers.rising_not_auto", up,
          "of them, those whose not-auto share in the 90 days before the last payment is higher "
          "than in the first 90 days")

    # immature mid flagged single-led at day 30 (the worklist the experiment would use)
    imm = [c for c in ctx.ids if ctx.state(c) == "IMMATURE" and ctx.team(c) >= 3]
    flagged = [c for c in imm if Ctx.workflow(ctx.first(c, 30)) == "single-led"]
    still = [c for c in flagged if any(p["created_at"] >= datetime(2026, 6, 1) for p in ctx.settled[c])]
    o.put("mid.immature.n", len(imm), "IMMATURE companies (activated from 8 Jan 2026) with team >= 3")
    o.put("mid.immature.single_led_30d", len(flagged),
          "of them, single-led in their first 30 days (historically ~90% of such mid companies lapse)")
    o.put("mid.immature.single_led_30d_paid_in_june", len(still),
          "of those, still paying in June 2026: reachable now")
    o.tables["mid_immature_single_led_30d"] = sorted(flagged)


# ---------------------------------------------------------------- 5. price

def _section_price(ctx: Ctx, o: Out):
    lap = [c for c in ctx.matured if ctx.exited(c)]   # paid-once-since-May are not exits
    tab = defaultdict(Counter)
    for c in lap:
        if ctx.last_payment(c):
            tab[ctx.seg(c)][_month(ctx.last_payment(c))] += 1
    o.tables["lapsed_last_payment_month_by_segment"] = {s: dict(sorted(v.items())) for s, v in tab.items()}
    for s in ("mid", "small", "offer"):
        tot = sum(tab[s].values())
        late = sum(v for k, v in tab[s].items() if k >= "2026-04")
        o.put("price.%s.lapsed_last_paid_from_apr2026" % s, late,
              "exited (LAPSED, no payment since 1 May) %s companies whose last settled payment is "
              "in April 2026 or later (Fintech A free SPEI from April 2026)" % s)
        o.put("price.%s.lapsed_total" % s, tot, "exited (LAPSED, no payment since 1 May) %s companies" % s)
        o.put("price.%s.lapsed_last_paid_2025" % s,
              sum(v for k, v in tab[s].items() if k <= "2025-12"),
              "LAPSED %s companies whose last settled payment was in 2025" % s)
    # own-funds share trend of a stable base (non-offer, activated before Apr 2025)
    base = [c for c in ctx.ids if not ctx.is_offer(c) and ctx.act(c) < datetime(2025, 4, 1)]
    mm = defaultdict(Counter)
    for c in base:
        for p in ctx.settled[c]:
            mm[_month(p["created_at"])][p["funding"]] += 1
    tr = {k: {"payments": v["OWN_FUNDS"] + v["CREDIT_LINE"],
              "own_funds_share": _r(_div(v["OWN_FUNDS"], v["OWN_FUNDS"] + v["CREDIT_LINE"]))}
          for k, v in sorted(mm.items()) if "2025-04" <= k <= "2026-06"}
    o.tables["stable_base_monthly_payments_and_own_funds_share"] = tr
    pre = [v["own_funds_share"] for k, v in tr.items() if k < "2026-04" and v["own_funds_share"] is not None]
    post = [v["own_funds_share"] for k, v in tr.items() if k >= "2026-04" and v["own_funds_share"] is not None]
    o.put("price.own_funds_share_before_apr2026", _mean(pre),
          "non-offer companies activated before Apr 2025: mean monthly own-funds share of "
          "settled payments, Apr 2025 - Mar 2026", "share")
    o.put("price.own_funds_share_apr_jun2026", _mean(post),
          "same, Apr-Jun 2026 (own-funds payments are the ones free SPEI could take)", "share")

    # exit survey: reproduce the trigger
    W0, W1 = datetime(2026, 1, 1), datetime(2026, 7, 1)
    sends = defaultdict(list)
    for c in ctx.ids:
        end = ctx.C[c]["offer_ends_at"]
        if end and W0 <= end < W1:
            sends[c].append(("offer_end", end))
        ts = [p["created_at"] for p in ctx.settled[c]] + [W1]
        for a, b in zip(ts, ts[1:]):
            t = a + timedelta(days=60)
            if t <= b and W0 <= t < W1:
                sends[c].append(("gap_60d", t))
    n_sends = sum(len(v) for v in sends.values())
    o.put("survey.sends_modelled", n_sends,
          "exit-survey sends Jan-Jun 2026 reproduced from the trigger: one at offer end, one when "
          "60 days pass after a settled payment without another (once per gap). Sales reports 774")
    o.put("survey.companies_modelled", len(sends), "distinct recipients (Sales reports 521)")
    o.put("survey.companies_more_than_once", sum(len(v) > 1 for v in sends.values()),
          "recipients with more than one send (Sales reports 240)")
    trig = Counter(k for v in sends.values() for k, _ in v)
    o.put("survey.sends_at_offer_end", trig.get("offer_end", 0),
          "sends triggered by the end of the FIN0_120 offer")
    o.put("survey.share_sends_at_offer_end", _div(trig.get("offer_end", 0), n_sends),
          "survey.sends_at_offer_end / survey.sends_modelled", "share")
    st = Counter(ctx.state(c) for c in sends)
    o.tables["survey_recipients_by_state"] = dict(st)
    back = sum(1 for c, v in sends.items()
               if any(p["created_at"] > min(t for _, t in v) for p in ctx.settled[c]))
    o.put("survey.recipients_paid_again", back,
          "recipients with a settled payment after their first send (they had not left)")
    o.put("survey.recipients_offer", sum(ctx.is_offer(c) for c in sends), "recipients that are offer companies")
    o.put("survey.answered", 58, "from Annex 2 (not in the data)")
    o.put("survey.price_answers", 31, "from Annex 2 (not in the data)")

    # revenue split
    tot = defaultdict(float)
    for m in ctx.ds.monthly_economics:
        for k in ("payment_fee_revenue_mxn", "financing_fee_revenue_mxn", "cost_of_funds_mxn",
                  "provider_cost_mxn", "support_cost_mxn", "contribution_mxn", "credit_funded_mxn"):
            tot[k] += _f(m[k])
    for k, v in tot.items():
        o.put("econ.total.%s" % k.replace("_mxn", ""), v,
              "sum of %s over monthly_economics.csv (activation to June 2026)" % k, "MXN")
    o.put("econ.spei_fee_net_of_provider_cost", tot["payment_fee_revenue_mxn"] - tot["provider_cost_mxn"],
          "payment fee revenue - provider cost, all time", "MXN")
    o.put("econ.financing_margin", tot["financing_fee_revenue_mxn"] - tot["cost_of_funds_mxn"],
          "financing fee revenue - cost of funds, all time", "MXN")
    pays = [p for c in ctx.ids for p in ctx.settled[c]]
    o.put("econ.avg_payment_mxn", _mean([_f(p["amount_mxn"]) for p in pays]),
          "mean amount of a settled payment", "MXN")
    o.put("econ.median_payment_mxn", _median([_f(p["amount_mxn"]) for p in pays]),
          "median amount of a settled payment", "MXN")
    amt = Counter()
    for c in ctx.ids:
        if ctx.is_offer(c):
            continue
        for p in ctx.settled[c]:
            amt[p["funding"]] += _f(p["amount_mxn"])
    o.put("econ.no_offer_credit_share_amount", _div(amt["CREDIT_LINE"], sum(amt.values())),
          "share of non-offer settled amount funded by CREDIT_LINE", "share")


# ---------------------------------------------------------------- 6. segments and value

def _monthly_index(a, month):
    y, m = map(int, month.split("-"))
    return (y - a.year) * 12 + m - a.month


def _section_value(ctx: Ctx, o: Out):
    mat = ctx.matured
    rows = []
    total12 = 0.0
    for s in ("offer", "mid", "small", "immature"):
        pop = ([c for c in ctx.ids if ctx.state(c) == "IMMATURE"] if s == "immature"
               else [c for c in mat if ctx.seg(c) == s])
        st = ctx.lapse_stats(pop)
        act_months = [_f(m["contribution_mxn"]) for c in pop for m in ctx.econ.get(c, {}).values()
                      if (m["settled_payments"] or 0) > 0]
        c12 = sum(_f(m["contribution_mxn"]) for c in pop for k, m in ctx.econ.get(c, {}).items()
                  if k in LAST12)
        total12 += c12
        active_now = [c for c in pop if ctx.state(c) == "ACTIVE"]
        shares = [_f(ctx.R[c].billpay_share_3m) for c in active_now
                  if ctx.R[c].billpay_share_3m is not None]
        rows.append({
            "segment": s, "n": st["n"], "states": st["states"],
            "lapse_rate": st["lapse_rate"] if s != "immature" else None,
            "avg_monthly_contribution_when_active": _r(_mean(act_months), 0),
            "avg_monthly_contribution_active_now_apr_jun": _r(_div(
                sum(_f(ctx.R[c].contribution_3m_mxn) for c in active_now), 3 * len(active_now)), 0),
            "contribution_last_12m": _r(c12, 0),
            "median_billpay_share_3m_active": _r(_median(shares)),
        })
    for r in rows:
        r["share_of_contribution_last_12m"] = _r(_div(r["contribution_last_12m"], total12))
        s = r["segment"]
        o.put("seg.%s.n" % s, r["n"], "companies in segment %s (%s)" % (
            s, "activated from 8 Jan 2026" if s == "immature" else "matured"))
        o.put("seg.%s.avg_monthly_contribution_when_active" % s,
              r["avg_monthly_contribution_when_active"],
              "mean contribution_mxn over company-months with settled_payments > 0", "MXN")
        o.put("seg.%s.avg_monthly_contribution_active_now" % s,
              r["avg_monthly_contribution_active_now_apr_jun"],
              "ACTIVE companies of the segment: contribution_3m_mxn / 3, averaged", "MXN")
        o.put("seg.%s.contribution_last_12m" % s, r["contribution_last_12m"],
              "sum of contribution_mxn Jul 2025 - Jun 2026", "MXN")
        o.put("seg.%s.share_of_contribution_last_12m" % s, r["share_of_contribution_last_12m"],
              "segment contribution last 12 months / total", "share")
    o.tables["segment_table"] = rows
    o.put("econ.contribution_last_12m", total12, "sum of contribution_mxn Jul 2025 - Jun 2026", "MXN")

    # run-rate of active mid in tenure months 4-12
    vals = []
    for c in mat:
        if ctx.seg(c) != "mid" or ctx.state(c) != "ACTIVE":
            continue
        for k, m in ctx.econ.get(c, {}).items():
            if 3 <= _monthly_index(ctx.act(c), k) <= 11:
                vals.append(_f(m["contribution_mxn"]))
    o.put("mid.active_rr_months4_12", _mean(vals),
          "mean monthly contribution of today's ACTIVE mid companies in their tenure months 4-12 "
          "(the months in which lapsing mid companies drop out)", "MXN")

    # lost to LAPSED: pre-lapse run rate
    lost = {}
    for s in ("mid", "small", "offer"):
        cs = [c for c in mat if ctx.seg(c) == s and ctx.exited(c)]   # still paying: not lost
        rr_actual, rr_list = [], []
        for c in cs:
            if not ctx.last_payment(c):
                continue
            a, l = _month(ctx.act(c)), _month(ctx.last_payment(c))
            ms = [m for k, m in ctx.econ.get(c, {}).items() if a <= k <= l]
            if not ms:
                continue
            act = sum(_f(m["contribution_mxn"]) for m in ms)
            lst = act
            end = ctx.C[c]["offer_ends_at"]
            if end:
                for m in ms:
                    if m["month"] <= _month(end):
                        lst += _f(m["credit_funded_mxn"]) * FIN_FEE - _f(m["financing_fee_revenue_mxn"])
            rr_actual.append(act / len(ms))
            rr_list.append(lst / len(ms))
        lost[s] = {"lapsed": len(cs),
                   "pre_lapse_monthly_rr_mean": _r(_mean(rr_actual), 0),
                   "annual_lost_actual": _r(12 * sum(rr_actual), 0),
                   "pre_lapse_monthly_rr_mean_list_price": _r(_mean(rr_list), 0),
                   "annual_lost_list_price": _r(12 * sum(rr_list), 0)}
        o.put("lost.%s.annual" % s, lost[s]["annual_lost_actual"],
              "12 x sum over exited (LAPSED, no payment since 1 May) %s companies of their mean monthly contribution from activation "
              "month to last-payment month (pre-lapse run rate)" % s, "MXN/year")
        o.put("lost.%s.monthly_rr_mean" % s, lost[s]["pre_lapse_monthly_rr_mean"],
              "mean pre-lapse monthly run rate of LAPSED %s companies" % s, "MXN")
        o.put("lost.%s.annual_list_price" % s, lost[s]["annual_lost_list_price"],
              "same but offer months re-priced at the 2%% list financing fee", "MXN/year")
    o.tables["lost_to_lapsed"] = lost
    o.put("lost.total.annual", sum(v["annual_lost_actual"] or 0 for v in lost.values()),
          "sum of lost.<segment>.annual", "MXN/year")
    o.put("lost.no_offer.annual", (lost["mid"]["annual_lost_actual"] or 0) + (lost["small"]["annual_lost_actual"] or 0),
          "lost.mid.annual + lost.small.annual", "MXN/year")

    # at stake: active mid with rising / high unlinked share
    mid_active = [c for c in mat if ctx.seg(c) == "mid" and ctx.state(c) == "ACTIVE"]
    rising, high = [], []
    for c in mid_active:
        f1 = ctx.first(c, 90)
        na = ctx.R[c].not_auto_matched_share_3m
        if na is None or f1 is None:
            continue
        na = float(na)
        if na > 0.20:
            high.append(c)
        if na >= 0.15 and na > f1["not_auto"] + 0.05:
            rising.append(c)
    for key, cs, lab in (("rising", rising, "not-auto share Apr-Jun 2026 >= 15% and > 5 points "
                          "above their first 90 days"), ("high", high, "not-auto share Apr-Jun 2026 > 20%")):
        ann = 4 * sum(_f(ctx.R[c].contribution_3m_mxn) for c in cs)
        o.put("at_stake.mid_%s.n" % key, len(cs), "ACTIVE mid companies with %s" % lab)
        o.put("at_stake.mid_%s.annual_contribution" % key, ann,
              "4 x their contribution_3m_mxn (annualised Apr-Jun 2026)", "MXN/year")
        o.put("at_stake.mid_%s.monthly_per_company" % key, _div(ann / 12.0, len(cs)),
              "their mean monthly contribution", "MXN")
        o.tables["at_stake_mid_%s" % key] = sorted(cs)
    o.put("at_stake.mid_active.n", len(mid_active), "ACTIVE mid companies")

    # new mid per month
    y26 = [c for c in ctx.ids if ctx.act(c) >= datetime(2026, 1, 1) and not ctx.is_offer(c) and ctx.team(c) >= 3]
    o.put("flow.new_mid_per_month", len(y26) / 6.0,
          "companies with team >= 3 activated Jan-Jun 2026, per month", "companies/month")


# ---------------------------------------------------------------- 7. investment

def _months_saved(ship, lapse_after=3, horizon=12):
    """Cohort-months of contribution kept inside the horizon when cohorts activating in
    month m >= ship stop lapsing. A cohort of month m would lapse at month m + lapse_after
    (median mid lapser pays ~85 days), so it keeps horizon - (m + lapse_after) months."""
    return sum(max(0, horizon - (m + lapse_after)) for m in range(ship, horizon + 1))


def _cohorts_after(ship, horizon=12):
    return max(0, horizon - ship + 1)


def _section_investment(ctx: Ctx, o: Out):
    V = o.v
    rr_mid = V("mid.active_rr_months4_12") or 0
    rr_mid_low = V("lost.mid.monthly_rr_mean") or 0
    rr_mid_high = V("seg.mid.avg_monthly_contribution_active_now") or 0
    new_mid = V("flow.new_mid_per_month") or 0
    mid_lapse = V("seg.mid.lapse_rate") or 0
    low_unl = V("mid.first90.not_auto_lt10.lapse_rate") or 0
    rising_n = V("at_stake.mid_rising.n") or 0
    rising_rr = V("at_stake.mid_rising.monthly_per_company") or 0
    haz_gap = (V("mid.survivors150.rising.lapse_rate") or 0) - (V("mid.survivors150.flat.lapse_rate") or 0)
    avg_pay = V("econ.avg_payment_mxn") or 1
    credit_share = V("econ.no_offer_credit_share_amount") or 0
    offer_list_during = V("offer.list_price_contribution_during_per_company") or 0
    offer_after_pm = V("offer.contribution_per_company_month_after") or 0
    forgone_pc = V("offer.forgone_fee_per_company") or 1
    incr_share = V("offer.incremental_share_of_takers") or 0
    lapsed_total = V("states.exits") or 0
    lost_rr = _div((V("lost.mid.annual_list_price") or 0) + (V("lost.small.annual_list_price") or 0)
                   + (V("lost.offer.annual_list_price") or 0), 12.0 * lapsed_total) or 0
    desk_gap = max(0.0, (V("mid.erp.DESKTOP_ERP.lapse_rate") or 0) - (V("seg.mid.lapse_rate") or 0)) * 2
    prov_a_own_pay = sum(1 for c in ctx.ids for p in ctx.settled[c]
                         if p["funding"] == "OWN_FUNDS" and p["provider"] == "PROV_A"
                         and datetime(2025, 7, 1) <= p["created_at"] < datetime(2026, 7, 1))

    COSTS = {  # Annex 7: eng-weeks, designer-weeks, CS hours, external MXN
        "A": (24, 4, 60, 180000), "B": (32, 6, 40, 260000), "C": (16, 2, 30, 150000),
        "D": (8, 2, 40, 240000), "E": (14, 1, 30, 120000), "F": (8, 1, 10, 40000)}
    NAMES = {"A": "Link every payment to its invoices", "B": "Desktop ERP integration",
             "C": "Collections pilot", "D": "Price and win-back", "E": "Move own funds A -> B",
             "F": "Measurement and a retention experiment"}

    def cost(k):
        ew, dw, cs, ext = COSTS[k]
        return ew * ENG_WEEK_MXN + ext

    opts = {}

    # ---- A
    def opt_a(case):
        p = {"low": dict(delta=(mid_lapse - low_unl) / 2, ship=4, rr=rr_mid_low, capture=0.25),
             "base": dict(delta=mid_lapse - low_unl, ship=3, rr=rr_mid, capture=0.5),
             "high": dict(delta=mid_lapse - max(0.0, low_unl - 0.10), ship=2, rr=rr_mid_high, capture=0.75)}[case]
        new = new_mid * _months_saved(p["ship"]) * p["delta"] * p["rr"]
        at_risk = rising_n * haz_gap * p["capture"] * rising_rr * (12 - p["ship"]) / 2.0
        exit_rr = 12 * (new_mid * _cohorts_after(p["ship"]) * p["delta"] * p["rr"]
                        + rising_n * haz_gap * p["capture"] * rising_rr)
        return new + at_risk, exit_rr, dict(p, new_cohorts=round(new), at_risk=round(at_risk))
    # ---- B
    def opt_b(case):
        p = {"low": dict(ship=9, reach=0.41, delta=desk_gap / 2, rr=rr_mid_low),
             "base": dict(ship=7, reach=0.41, delta=desk_gap, rr=rr_mid),
             "high": dict(ship=6, reach=0.41, delta=desk_gap * 1.5, rr=rr_mid_high)}[case]
        new = new_mid * p["reach"] * _months_saved(p["ship"]) * p["delta"] * p["rr"]
        at_risk = rising_n * p["reach"] * haz_gap * 0.5 * rising_rr * (12 - p["ship"]) / 2.0
        exit_rr = 12 * (new_mid * p["reach"] * _cohorts_after(p["ship"]) * p["delta"] * p["rr"]
                        + rising_n * p["reach"] * haz_gap * 0.5 * rising_rr)
        return new + at_risk, exit_rr, dict(p, desk_gap=round(desk_gap, 3))
    # ---- C
    def opt_c(case):
        p = {"low": dict(run_rate=4.5e6, fee=0.0015, cannibal=credit_share, new_to_billpay=0.1),
             "base": dict(run_rate=9e6, fee=0.003, cannibal=credit_share * 0.75, new_to_billpay=0.25),
             "high": dict(run_rate=9e6, fee=0.003, cannibal=0.0, new_to_billpay=0.5)}[case]
        # ship at month 3 (16 eng-weeks), linear ramp to run-rate by month 6, flat to month 12
        ramp = {4: 1 / 3.0, 5: 2 / 3.0}
        vols = [p["run_rate"] * (ramp.get(m, 1.0) if m >= 4 else 0.0) for m in range(1, 13)]
        coll = sum(vols)
        fee = coll * p["fee"]
        spei = coll / avg_pay * p["new_to_billpay"] * (SPEI_FEE - 3.25)
        # cannibalised financing margin starts after the Lending change (6-10 weeks)
        cann = coll * p["cannibal"] * (FIN_FEE - COST_OF_FUNDS)
        inc = fee + spei - cann
        exit_rr = 12 * p["run_rate"] * (p["fee"] + p["new_to_billpay"] * (SPEI_FEE - 3.25) / avg_pay
                                        - p["cannibal"] * (FIN_FEE - COST_OF_FUNDS))
        return inc, exit_rr, dict(p, collected_12m=round(coll), collection_fees=round(fee),
                                  spei_fees_net=round(spei), cannibalised_margin=round(cann),
                                  avg_payment=round(avg_pay))
    # ---- D
    def opt_d(case):
        p = {"low": dict(incr=incr_share * 0.5, winback=0.02, budget_new=0.5),
             "base": dict(incr=incr_share, winback=0.05, budget_new=0.5),
             "high": dict(incr=min(1.0, incr_share * 1.5), winback=0.10, budget_new=0.5)}[case]
        ext = COSTS["D"][3]
        takers = ext * p["budget_new"] / forgone_pc
        incr = takers * p["incr"]
        post_months = 5  # launch month 2, 120-day offer, ~5 post-offer months inside 12
        new = incr * (offer_list_during + offer_after_pm * post_months)
        returners = lapsed_total * p["winback"]
        # returners: 2 free months (cost of funds only, ~0), then 6 months at list-price run
        # rate with the offer cohort's post-offer survival (~half)
        wb = returners * lost_rr * 6 * 0.5
        exit_rr = 12 * (incr * offer_after_pm + returners * 0.5 * lost_rr)
        return new + wb, exit_rr, dict(p, takers=round(takers, 1), incremental_companies=round(incr, 1),
                                       returners=round(returners, 1), new_part=round(new),
                                       winback_part=round(wb))
    # ---- E
    def opt_e(case):
        p = {"low": dict(sign=5 / 9.0 * 0.6, matcher_part=0.25, ship=5),
             "base": dict(sign=5 / 9.0, matcher_part=0.33, ship=4),
             "high": dict(sign=5 / 9.0, matcher_part=0.5, ship=4)}[case]
        own_share = V("seg.mid.n") and _div(sum(1 for c in ctx.matured if ctx.seg(c) == "mid"
                                                and ctx.C[c]["has_own_funds_account"] == "Y"),
                                            V("seg.mid.n")) or 0
        a_inc, a_exit, a_p = opt_a("base")
        scale = p["sign"] * p["matcher_part"] * own_share
        extra_cost = prov_a_own_pay * p["sign"] * 0.5 * (12 - p["ship"]) / 12.0
        inc = a_inc * scale * (12 - p["ship"]) / 9.0 - extra_cost
        exit_rr = a_exit * scale - prov_a_own_pay * p["sign"] * 0.5
        return inc, exit_rr, dict(p, own_funds_share_mid=_r(own_share), scale_vs_A=_r(scale),
                                  extra_provider_cost=round(extra_cost))
    # ---- F
    def opt_f(case):
        flagged_rate = _div(V("mid.first30.single_led.n") or 0, V("seg.mid.n") or 1) or 0
        sl = V("mid.first30.single_led.lapse_rate") or 0
        bl = V("mid.first30.bulk_led.lapse_rate") or 0
        convert = {"low": 0.0, "base": 0.0, "high": 0.25}[case]
        treated = new_mid * flagged_rate * 0.5  # half treated, half comparison
        inc = treated * _months_saved(2) * convert * (sl - bl) * rr_mid
        exit_rr = 12 * treated * _cohorts_after(2) * convert * (sl - bl) * rr_mid
        return inc, exit_rr, dict(flagged_share=_r(flagged_rate), treated_per_month=_r(treated, 2),
                                  conversion_to_bulk=convert, lapse_single_led=sl, lapse_bulk_led=bl)

    fns = {"A": opt_a, "B": opt_b, "C": opt_c, "D": opt_d, "E": opt_e, "F": opt_f}
    for k, fn in fns.items():
        ew, dw, cs, ext = COSTS[k]
        cases = {}
        for case in ("low", "base", "high"):
            inc, exit_rr, params = fn(case)
            cases[case] = {"incremental_12m": round(inc), "cost": cost(k),
                           "net_12m": round(inc - cost(k)),
                           "net_12m_cash": round(inc - ext),
                           "exit_run_rate_annual": round(exit_rr),
                           "net_24m": round(inc + exit_rr - cost(k)),
                           "params": params}
        opts[k] = {"name": NAMES[k], "eng_weeks": ew, "designer_weeks": dw, "cs_hours": cs,
                   "external_mxn": ext, "cost": cost(k), "cases": cases}
        for case in ("low", "base", "high"):
            c = cases[case]
            o.put("invest.%s.%s.net_12m" % (k, case), c["net_12m"],
                  "option %s, %s case: incremental contribution Jul 2026-Jun 2027 minus (eng-weeks x "
                  "28,000 + external budget)" % (k, case), "MXN")
            o.put("invest.%s.%s.incremental_12m" % (k, case), c["incremental_12m"],
                  "option %s, %s case: incremental contribution Jul 2026-Jun 2027" % (k, case), "MXN")
            o.put("invest.%s.%s.exit_run_rate" % (k, case), c["exit_run_rate_annual"],
                  "option %s, %s case: annualised incremental contribution in month 12 "
                  "(context, not the measure)" % (k, case), "MXN/year")
        o.put("invest.%s.cost" % k, cost(k), "eng-weeks x 28,000 + external budget (Annex 7)", "MXN")

    # packages
    def package(keys):
        out = {}
        for case in ("low", "base", "high"):
            out[case] = {f: sum(opts[k]["cases"][case][f] for k in keys)
                         for f in ("incremental_12m", "cost", "net_12m", "net_12m_cash",
                                   "exit_run_rate_annual", "net_24m")}
        return out
    packs = {"A+F": package(["A", "F"]), "A+F+C": package(["A", "F", "C"]),
             "A+F+B": package(["A", "F", "B"]), "D": package(["D"]), "C": package(["C"])}
    for name, pk in packs.items():
        o.put("invest.package.%s.base.net_12m" % name, pk["base"]["net_12m"],
              "sum of base-case net_12m of %s" % name, "MXN")
        o.put("invest.package.%s.base.net_24m" % name, pk["base"]["net_24m"],
              "sum of base-case net_24m of %s (12m + one year at the month-12 run rate)" % name, "MXN")

    assumptions = {
        "horizon": "12 months from 6 Jul 2026 (Jul 2026 - Jun 2027). Month 1 = July 2026.",
        "measure": "net_12m = incremental contribution in the horizon - (eng-weeks x MXN 28,000 + "
                   "external budget). Engineering is not extra cash: net_12m_cash leaves it out. "
                   "exit_run_rate_annual and net_24m (net_12m + one more year at the month-12 run "
                   "rate, no new cohorts) are context for options whose value starts late.",
        "A": "Stage 1 live after ship month (low 4, base 3, high 2). Mid companies that activate "
             "from then on lapse less: base from %.1f%% (mid today) to %.1f%% (mid with < 10%% "
             "unlinked in first 90 days), low half that gap, high 10 points further. A kept company "
             "contributes from its would-be lapse (~3 months after activation, median mid lapser "
             "day %s) at base MXN %.0f/month (active mid tenure months 4-12), low MXN %.0f "
             "(lapsed mid pre-lapse run rate), high MXN %.0f (active mid Apr-Jun 2026). New mid "
             "companies: %.1f/month (Jan-Jun 2026). Plus the %d ACTIVE mid companies with rising "
             "unlinked share: their extra lapse risk (%.0f%% vs %.0f%% for mid survivors past day "
             "150 with rising vs flat not-auto) is cut by 25/50/75%%; saved months = half the "
             "months left after ship." % (
                 100 * mid_lapse, 100 * low_unl, V("mid.lapsed_last_payment_day_median"), rr_mid,
                 rr_mid_low, rr_mid_high, new_mid, rising_n,
                 100 * (V("mid.survivors150.rising.lapse_rate") or 0),
                 100 * (V("mid.survivors150.flat.lapse_rate") or 0)),
        "B": "Vendor certification 8-12 weeks plus 32 eng-weeks: live month 7 (low 9, high 6). "
             "Reaches 41%% of mid companies (Annex 7). Lapse cut for them = 2 x (desktop-ERP mid "
             "lapse - all mid lapse) = %.1f points (low half, high 1.5x), same run rates as A." % (100 * desk_gap),
        "C": "Pilot live month 4, linear ramp to the run-rate by month 6 (end of Q2), flat after. "
             "Base: MXN 9M/month collected, 0.3%% fee accepted, 25%% of the supplier payments it "
             "funds are new to BillPay (MXN 9 - 3.25 provider cost each, avg payment MXN %.0f), and "
             "%.0f%% of the funded amount would otherwise have used the credit line (0.75 x the "
             "%.0f%% non-offer credit share; needs the Lending change) and loses the 1.5%% margin. "
             "Low: MXN 4.5M/month, fee negotiated to 0.15%%, full credit share cannibalised, 10%% new "
             "payments. High: Lending change never happens so only own funds are used (no "
             "cannibalisation), 50%% new payments." % (avg_pay, 75 * credit_share, 100 * credit_share),
        "D": "Half the MXN 240k discount budget funds a FIN0_120-like offer: %.0f forgone fee per "
             "company (2,398 payments / 300 companies) -> ~%.0f takers; incremental share of takers "
             "from the 2025 activation lift (%.0f%%; low half, high 1.5x). Each incremental company "
             "gives the offer cohort's list-price contribution during the offer (MXN %.0f) plus 5 "
             "post-offer months at MXN %.0f/month (offer cohort's actual blend, lapses included). "
             "The other half funds win-back: low 2%%, base 5%%, high 10%% of the %d LAPSED return; "
             "half of them stay 6 months at the lapsed list-price run rate (MXN %.0f/month). No "
             "win-back response rate exists in the data." % (
                 forgone_pc, COSTS["D"][3] * 0.5 / forgone_pc, 100 * incr_share, offer_list_during,
                 offer_after_pm, lapsed_total, lost_rr),
        "E": "Equivalent to the matcher part of A (base one third of A's effect) for mid companies "
             "with own funds that sign the new contract (5 of 9 signed in 2025), live month 4; minus "
             "MXN 0.50 per moved own-funds payment (%d own-funds Provider A payments in the last 12 "
             "months). A's retry on Provider A's next-day file gets the same matcher gain without "
             "contracts, and Provider A has promised same-day detail." % prov_a_own_pay,
        "F": "Pure measurement in low and base (no direct contribution). High: the tested change "
             "(Customer Success moves single-led new mid companies to a bulk file with UUID at day "
             "30, half treated, half comparison) converts 25% of treated companies, each moving "
             "from the single-led to the bulk-led lapse rate.",
    }

    # capacity plan for A + F
    plan = {
        "Q3 2026 (Jul-Sep)": {"eng_weeks": {"A stage 1 (UUID-required bulk template, matcher retry on "
                                            "Provider A next-day file, matching screen)": 12,
                                            "F (retention view + experiment instrumentation)": 8},
                              "designer_weeks": {"A": 2, "F": 1},
                              "cs_hours": {"A (move bulk users to the UUID template)": 30,
                                           "F (day-30 onboarding of new mid companies, treatment arm)": 10},
                              "external_mxn": {"A": 90000, "F": 40000}},
        "Q4 2026 (Oct-Dec)": {"eng_weeks": {"A stage 2 (multi-invoice and partial payments), gated "
                                            "on stage-1 metrics and F's first readout": 12},
                              "designer_weeks": {"A": 2},
                              "cs_hours": {"A": 30},
                              "external_mxn": {"A": 90000}},
    }
    tot = {"eng_weeks": 0, "designer_weeks": 0, "cs_hours": 0, "external_mxn": 0}
    perq = {}
    for q, d in plan.items():
        perq[q] = {k: sum(v.values()) for k, v in d.items()}
        for k in tot:
            tot[k] += perq[q][k]
    limits = {"eng_weeks": 72, "designer_weeks": 12, "cs_hours": 160, "external_mxn": 900000}
    qlimits = {"eng_weeks": 36, "designer_weeks": 6}
    fits = all(tot[k] <= limits[k] for k in limits) and all(
        perq[q][k] <= qlimits[k] for q in perq for k in qlimits)
    capacity = {"plan": plan, "per_quarter": perq, "total": tot, "limits": limits,
                "per_quarter_limits": qlimits, "fits": fits,
                "left": {k: limits[k] - tot[k] for k in limits},
                "use_of_what_is_left": (
                    "Not filled with B, C, D or E: none clears the measure (see options). The CS hours "
                    "left go to the treatment arm: ~2 hours per flagged single-led new mid company "
                    "(the %d flagged today, %d of them still paying in June, plus ~%.0f a month). "
                    "Engineering left is the buffer against Provider A slipping (it delayed two "
                    "earlier commitments by 4 and 9 weeks) and the gate for Q4: if F shows no effect "
                    "by week 10, stage 2 of A stops and the 12 eng-weeks go back." % (
                        V("mid.immature.single_led_30d") or 0,
                        V("mid.immature.single_led_30d_paid_in_june") or 0,
                        new_mid * (_div(V("mid.first30.single_led.n") or 0, V("seg.mid.n") or 1) or 0)))}
    o.put("capacity.A_F.eng_weeks", tot["eng_weeks"], "eng-weeks used by A + F (of 72)", "eng-weeks")
    o.put("capacity.A_F.fits", fits, "A + F within every total and per-quarter limit of Annex 7")
    o.tables["investment"] = {"options": opts, "packages": packs, "assumptions": assumptions,
                              "capacity_plan_A_F": capacity}


# ---------------------------------------------------------------- 8. interviews

def _interviews(ctx: Ctx, o: Out):
    out = []
    for eid, cid, when, status, quote in INTERVIEWS:
        if cid not in ctx.C:
            out.append({"id": eid, "company_id": cid, "present": False})
            continue
        co = ctx.C[cid]
        r = ctx.R[cid]
        ps = ctx.settled[cid]
        byq = defaultdict(Counter)
        files = defaultdict(set)
        for p in ps:
            q = _quarter(p["created_at"])
            byq[q]["payments"] += 1
            byq[q][p["origin"]] += 1
            byq[q][p["provider"]] += 1
            byq[q][p["funding"]] += 1
            byq[q][ctx.link[p["payment_id"]]] += 1
            if p["batch_id"]:
                files[q].add(p["batch_id"])
        quarters = {}
        for q, cnt in sorted(byq.items()):
            n = cnt["payments"]
            bulk = cnt["BULK_FILE"] + cnt["BULK_FILE_V2"]
            quarters[q] = {"payments": n,
                           "origin": {k: cnt[k] for k in ("SINGLE", "INVOICES_MODULE", "BULK_FILE",
                                                          "BULK_FILE_V2", "SCHEDULED") if cnt[k]},
                           "prov_a_share": _r(cnt["PROV_A"] / n), "own_funds_share": _r(cnt["OWN_FUNDS"] / n),
                           "not_auto_share": _r((cnt["MANUAL"] + cnt["NEVER"]) / n),
                           "bulk_payments_per_file": _r(_div(bulk, len(files[q])), 2) if files[q] else None}
        share = defaultdict(lambda: [0.0, 0.0])
        for ob in ctx.ix.obligations.get(cid, []):
            if ob["due_at"] and ob["settled_channel"] in ("BILLPAY", "OUTSIDE"):
                q = _quarter(datetime.combine(ob["due_at"], datetime.min.time()))
                share[q][1] += _f(ob["amount_mxn"])
                if ob["settled_channel"] == "BILLPAY":
                    share[q][0] += _f(ob["amount_mxn"])
        cov = [{"source": x["source"], "from": str(x["period_start"]), "to": str(x["period_end"]),
                "status": x["status"], "reason": x["reason"]} for x in ctx.ix.coverage.get(cid, [])]
        obl_types = Counter(ob["obligation_type"] for ob in ctx.ix.obligations.get(cid, []))
        outside_src = Counter(ob["channel_source"] for ob in ctx.ix.obligations.get(cid, [])
                              if ob["settled_channel"] == "OUTSIDE")
        sess = [m for m in ctx.ds.matching_sessions if m["company_id"] == cid]
        f30 = ctx.first(cid, 30)
        d = {
            "id": eid, "company_id": cid, "interview_date": when, "status_when_called": status,
            "quote_en": quote, "present": True,
            "retention_state": r.retention_state, "segment": ctx.seg(cid),
            "offer": co["offer_code"] or None, "channel": co["acquisition_channel"],
            "offer_ends_at": str(co["offer_ends_at"]) if co["offer_ends_at"] else None,
            "industry": co["industry"], "employee_band": co["employee_band"],
            "finance_team_size": co["finance_team_size"], "erp_type": co["erp_type"],
            "own_funds_account": co["has_own_funds_account"],
            "credit_line_mxn": _f(co["credit_line_mxn"]),
            "activated_at": str(co["activated_at"]),
            "last_payment": str(ctx.last_payment(cid)) if ps else None,
            "settled_payments": len(ps),
            "workflow_first30": Ctx.workflow(f30),
            "billpay_share_3m": _r(r.billpay_share_3m), "not_auto_matched_share_3m": _r(r.not_auto_matched_share_3m),
            "contribution_3m_mxn": _r(r.contribution_3m_mxn, 2),
            "coverage": cov, "obligation_types": dict(obl_types),
            "outside_known_via": dict(outside_src),
            "matching_sessions": len(sess), "matching_minutes": sum(m["minutes"] or 0 for m in sess),
            "by_quarter": quarters,
            "billpay_share_by_due_quarter": {q: _r(_div(v[0], v[1]), 2) for q, v in sorted(share.items())},
        }
        d["verdict"], d["reading"] = _interview_reading(eid, d)
        out.append(d)
    return out


def _interview_reading(eid, d):
    q = d["by_quarter"]
    qs = sorted(q)
    last_q = q[qs[-1]] if qs else {}
    st = d["retention_state"]
    if eid == "E01":
        return ("supports, with a twist", (
            "LAPSED, last payment %s. Not an offer company (ACCOUNTANT channel), %s employees but "
            "finance team %s, so it sits in 'small' by team size. In 2026Q1 it moved to Provider A "
            "bulk files and its not-auto share rose to %s before it stopped; BillPay share of what it "
            "paid fell from %s to %s. The accountant's preference is the stated reason; rising "
            "manual linking right before leaving is what the data adds." % (
                d["last_payment"], d["employee_band"], d["finance_team_size"],
                _pct(q.get("2026Q1", {}).get("not_auto_share")),
                _pct(d["billpay_share_by_due_quarter"].get("2026Q1")),
                _pct(d["billpay_share_by_due_quarter"].get("2026Q2")))))
    if eid == "E02":
        return ("supports; the friction is in its ERP, not in Clara's matching", (
            "LAPSED mid company (251+, team %s, DESKTOP_ERP, obligations via ERP_SYNC), last payment "
            "%s: it left in 2025, before Fintech A's free SPEI, consistent with 'it was not the "
            "price'. Its first 30 days were %s. Inside Clara most payments were linked (not-auto "
            "0-18%% by quarter, no matching sessions), so the double keying it describes is in the ERP: Clara links "
            "did not flow back. That points at B (or an export of links) more than at A." % (
                d["finance_team_size"], d["last_payment"], d["workflow_first30"])))
    if eid == "E03":
        return ("supports", (
            "LAPSED FIN0_120 company, finance team 1, %d payments in total, all credit-funded, last "
            "on %s, in the last weeks of its offer (ended %s). BillPay paid only %s-%s of its invoices even during "
            "the offer. It came for free financing; the 'fintech that does not charge' is a reason "
            "it gives, but it stopped paying in February, before Fintech A's April change." % (
                d["settled_payments"], d["last_payment"], (d["offer_ends_at"] or "")[:10],
                _pct(d["billpay_share_by_due_quarter"].get("2025Q4"), 0),
                _pct(d["billpay_share_by_due_quarter"].get("2026Q1"), 0))))
    if eid == "E04":
        return ("supports", (
            "Offer company, self-serve, team 1, no own-funds account; %d payments in six months "
            "(about one a month), last %s, days before its offer ended (%s). LAPSED: obligations kept "
            "arriving (it has suppliers) but it pays them outside." % (
                d["settled_payments"], d["last_payment"], (d["offer_ends_at"] or "")[:10])))
    if eid == "E05":
        return ("supports; price here means low usage, not Fintech A", (
            "Small company (1-10 employees), %d payments, last %s. It left in May 2025, a year "
            "before Fintech A's free SPEI. Its obligations kept arriving via ERP_SYNC and were paid "
            "OUTSIDE. MXN 9 per payment on a handful of payments is what 'expensive for how little "
            "we used it' means; the new accountant moved it to the bank." % (
                d["settled_payments"], d["last_payment"])))
    if eid == "E06":
        pf = [(k, v["bulk_payments_per_file"]) for k, v in sorted(q.items()) if v["bulk_payments_per_file"]]
        return ("supports: an at-risk active mid company", (
            "ACTIVE mid company (251+, team %s), the E06 story is in the data: in 2026Q2 it moved "
            "payments to Provider A bulk files (own funds %s of payments), bulk payments per file "
            "went %s, and its not-auto share is %s in Apr-Jun 2026 (%s in 2026Q2) against single "
            "digits in 2025. %d matching sessions, %d minutes. It is on the rising-unlinked list." % (
                d["finance_team_size"], _pct(q.get("2026Q2", {}).get("own_funds_share"), 0),
                " -> ".join("%s %.1f" % (k, v) for k, v in pf[-3:]),
                _pct(d["not_auto_matched_share_3m"], 0),
                _pct(q.get("2026Q2", {}).get("not_auto_share"), 0),
                d["matching_sessions"], d["matching_minutes"])))
    if eid == "E07":
        return ("supports: the retention pattern", (
            "ACTIVE, bulk-led from day one through Provider B with the UUID in the file: not-auto "
            "%s in Apr-Jun 2026, BillPay share %s, contribution MXN %s in three months. "
            "Credit-funded only (no own-funds account); the ask (60-day terms) is a credit ask. "
            "Team of %s with %s employees: team size undercounts its AP function." % (
                _pct(d["not_auto_matched_share_3m"], 0), _pct(d["billpay_share_3m"], 0),
                "{:,.0f}".format(d["contribution_3m_mxn"] or 0), d["finance_team_size"], d["employee_band"])))
    if eid == "E08":
        return ("supports", (
            "ACTIVE offer company that stayed: single payments (about %s per quarter, i.e. 4-5 a "
            "month), mostly own funds through Provider A, BillPay share %s. Small and simple; "
            "single-led works for small companies (small single-led lapse ~9%%)." % (
                last_q.get("payments"), _pct(d["billpay_share_3m"], 0))))
    if eid == "E09":
        return ("supports: a false 'inactive'", (
            "ACTIVE under Annex 1 (paid in May) but the dashboard calls it inactive in even months: "
            "it pays only SCHEDULED RCV/INFONAVIT every two months (%d payments in total). Its "
            "suppliers are paid OUTSIDE by the accountant (BillPay share %s)." % (
                d["settled_payments"], _pct(d["billpay_share_3m"], 0))))
    if eid == "E10":
        return ("supports: not lost, nothing due", (
            "NOT_DUE: no obligation due in April-June 2026; last payment %s. Construction, paid "
            "%s of its invoices through BillPay while it had them." % (
                d["last_payment"], _pct(d["billpay_share_by_due_quarter"].get("2025Q4"), 0))))
    if eid == "E11":
        return ("supports: seasonal", (
            "NOT_DUE school: heavy payments in 2025Q4 (also its free-financing months: offer "
            "until %s), few since; last payment %s; only one month of April-June 2026 had anything "
            "due. BillPay share of what it did pay: %s." % (
                (d["offer_ends_at"] or "")[:10], d["last_payment"], _pct(d["billpay_share_3m"], 0))))
    if eid == "E12":
        return ("supports, partly", (
            "INSUFFICIENT_DATA: SAT coverage %s. The disconnection matches the change of accounting "
            "firm in April. Its last payment (%s) predates it, so the firm taking over payments "
            "started earlier than the reconnection problem." % (
                "; ".join("%s %s-%s %s" % (c["status"], c["from"], c["to"], c["reason"] or "")
                          for c in d["coverage"]), d["last_payment"])))
    return ("n/a", "state %s" % st)


# ---------------------------------------------------------------- 9-10. limits, buyers

CANNOT_TELL = [
    ("Why a company left", "There is no churn reason field. The exit survey is anonymous (58 of 521 "
     "recipients answered), went out at offer end and after every 60-day gap, so it over-samples "
     "offer companies and seasonal payers and cannot be joined to a company."),
    ("Departures after 1 May 2026", "ACTIVE means any settled payment since 1 May 2026, so a company "
     "that left in May or June still looks ACTIVE. Fintech A's effect (from April 2026) is mostly "
     "outside what the LAPSED state can show yet."),
    ("Whether a bulk row carried a UUID", "payments.csv has no UUID or invoice-reference column. We "
     "infer it from the AUTO link landing within seconds of creation; a UUID that pointed to an "
     "invoice Clara never received would look like 'no UUID'."),
    ("Which supplier a payment paid", "payments.csv has no supplier_id, so an unlinked payment "
     "cannot be tied to a supplier and we cannot measure matcher precision on it."),
    ("Payments made outside Clara", "Only obligations Clara sees, and their settled_channel. A "
     "supplier paid from the bank without an obligation in Clara (or with UNKNOWN channel) is "
     "invisible; billpay_share is a lower-bound view of wallet share."),
    ("Customer time spent matching", "matching_sessions only covers companies with "
     "analytics_consent = Y and only since 15 Jan 2026; time spent reconciling in the customer's "
     "own ERP (E02's problem) is not measured at all."),
    ("Obligations during disconnections", "When SAT or ERP sync is DISCONNECTED or PARTIAL we do not "
     "know what was due, so NOT_DUE vs LAPSED cannot be decided for those companies."),
    ("Price elasticity", "Every company paid MXN 9 per SPEI payment; there is no price variation to "
     "estimate how many would stay at MXN 0, and no data on Fintech A usage."),
    ("Whether the offer brought customers who would not have come", "There is no control group: "
     "the lift in Sales/self-serve activations in Sep-Dec 2025 could be seasonality or sales effort."),
    ("Who uses BillPay inside the customer", "finance_team_size is what Sales recorded, once. We do "
     "not know who pays (owner, analyst or the accounting firm), which matters for E01, E05, E09, E12."),
    ("Collections demand", "Nothing in the packet shows receivables, customer invoices issued, or "
     "willingness to pay a 0.3% collection fee."),
    ("Matcher quality", "We see that a link exists, not whether it is right. MANUAL links tell us "
     "where the matcher failed, not where it linked the wrong invoice."),
]


def _section_who_buys(ctx: Ctx, o: Out):
    mat = ctx.matured
    rows = {}
    for s in ("small", "mid", "offer"):
        pop = [c for c in mat if ctx.seg(c) == s]
        org = Counter()
        amt = Counter()
        for c in pop:
            for p in ctx.settled[c]:
                org[p["origin"]] += 1
                amt[p["funding"]] += _f(p["amount_mxn"])
        n = sum(org.values()) or 1
        rows[s] = {"n": len(pop), "lapse_rate": ctx.lapse_stats(pop)["lapse_rate"],
                   "origin_share": {k: _r(v / n) for k, v in org.most_common()},
                   "credit_share_amount": _r(_div(amt["CREDIT_LINE"], sum(amt.values()))),
                   "median_credit_line": _median([_f(ctx.C[c]["credit_line_mxn"]) for c in pop]),
                   "channel": dict(Counter(ctx.C[c]["acquisition_channel"] for c in pop)),
                   "erp": dict(Counter(ctx.C[c]["erp_type"] for c in pop))}
    o.tables["who_buys"] = rows
    ch = {}
    pre = [c for c in mat if not ctx.is_offer(c)]
    for v in ("ACCOUNTANT", "SALES", "SELF_SERVE"):
        ch[v] = ctx.lapse_stats([c for c in pre if ctx.C[c]["acquisition_channel"] == v])["lapse_rate"]
        o.put("who.no_offer.channel.%s.lapse_rate" % v, ch[v],
              "lapse rate of matured non-offer companies acquired via %s" % v, "share")
    fin = o.v("econ.total.financing_fee_revenue") or 0
    pf = o.v("econ.total.payment_fee_revenue") or 0
    o.put("who.financing_share_of_revenue", _div(fin, fin + pf),
          "financing fee revenue / (financing + payment fee revenue), all time", "share")


# ---------------------------------------------------------------- findings

def _findings(o: Out) -> List[dict]:
    V = lambda k: o.metrics.get(k, {}).get("value")
    F = []

    def add(title, number, detail):
        F.append({"title": title, "number": number, "detail": detail})

    if (V("rule2.min_payments") or 1) <= 1:   # Annex 1's rule: the finding as the memo tells it
        add("The dashboard's 'half inactive' is mostly not lost",
            "%s of %s" % (V("states.LAPSED"), V("dashboard.matured_companies")),
            "%s of %s companies older than six months had no payment in the last 30 days, but %s paid "
            "since 1 May (%s of them only bimonthly RCV/INFONAVIT), %s had nothing due and %s lost their "
            "SAT/ERP connection. Really lapsed: %s (%s)." % (
                V("dashboard.inactive_30d"), V("dashboard.matured_companies"),
                V("dashboard.inactive_by_state.ACTIVE"), V("dashboard.inactive_active_scheduled_only"),
                V("dashboard.inactive_by_state.NOT_DUE"), V("dashboard.inactive_by_state.INSUFFICIENT_DATA"),
                V("states.LAPSED"), _pct(V("states.lapse_rate_matured"))))
    else:
        # Every count below adds up: the dashboard's inactive split, plus the LAPSED that paid
        # once in the last 30 days, gives all LAPSED; minus those that paid since 1 May gives exits.
        extra = V("dashboard.lapsed_paid_last_30d") or 0
        add("The dashboard's 'half inactive' overstates churn",
            "%s of %s" % (V("states.LAPSED"), V("dashboard.matured_companies")),
            "%s of %s companies older than six months had no payment in the last 30 days: %s are "
            "ACTIVE (%s or more payments since 1 May), %s had nothing due, %s lost their SAT/ERP "
            "connection and %s are LAPSED. %s LAPSED in all (%s)%s. %s of them paid since 1 May, "
            "fewer than %s times (%s on the bimonthly RCV/INFONAVIT schedule); without them, %s "
            "left (%s)." % (
                V("dashboard.inactive_30d"), V("dashboard.matured_companies"),
                V("dashboard.inactive_by_state.ACTIVE"), V("rule2.min_payments"),
                V("dashboard.inactive_by_state.NOT_DUE"), V("dashboard.inactive_by_state.INSUFFICIENT_DATA"),
                V("dashboard.inactive_by_state.LAPSED"),
                V("states.LAPSED"), _pct(V("states.lapse_rate_matured")),
                ", %s of them paid once in the last 30 days" % extra if extra else "",
                V("states.lapsed_by_threshold"), V("rule2.min_payments"),
                V("states.lapsed_by_threshold_scheduled_only"),
                V("states.exits"), _pct(V("states.exit_rate_matured"))))
    add("The month-5 drop is the end of the FIN0_120 offer",
        "%s%% -> %s%%" % (V("curves.offer.30d.p4"), V("curves.offer.30d.p5")),
        "Offer companies fall from %s%% paying in period 4 to %s%% in period 5 (offer ends day 120). "
        "Non-offer companies: %s%% -> %s%%. The non-offer odd/even sawtooth (%.1f points) is "
        "bimonthly payers and disappears with a 60-day window." % (
            V("curves.offer.30d.p4"), V("curves.offer.30d.p5"), V("curves.no_offer.30d.p4"),
            V("curves.no_offer.30d.p5"), V("curves.no_offer_30d.odd_minus_even_p7plus") or 0))
    ratio = _div(V("offer.lapse_rate"), V("no_offer.lapse_rate"))
    add("Offer companies lapse %.1fx more and lost money while free" % (ratio or 0),
        "%s vs %s" % (_pct(V("offer.lapse_rate"), 0), _pct(V("no_offer.lapse_rate"), 0)),
        "%s of the %s LAPSED came with the offer; one-person finance teams in the offer lapse %s. "
        "Contribution %s during the offer months, %s after. Finance's figures reproduce: %s free "
        "payments, %s financed." % (
            V("offer.lapsed"), V("states.LAPSED"), _pct(V("offer.team1.lapse_rate"), 0),
            _mxn(V("offer.contribution_during_offer_months")), _mxn(V("offer.contribution_after_offer_months")),
            "{:,}".format(V("offer.free_financed_payments") or 0), _mxn(V("offer.free_financed_mxn"))))
    add("Mid-size companies that pay one by one leave",
        "%s vs %s" % (_pct(V("mid.first30.single_led.lapse_rate"), 0), _pct(V("mid.first30.bulk_led.lapse_rate"), 0)),
        "Mid companies (finance team >= 3) lapse %s vs %s for small. Those whose first 30 days are "
        "mostly SINGLE payments lapse %s; those on bulk files %s. %s of %s mid companies activated "
        "this year are single-led today." % (
            _pct(V("seg.mid.lapse_rate"), 0), _pct(V("seg.small.lapse_rate"), 0),
            _pct(V("mid.first30.single_led.lapse_rate"), 0), _pct(V("mid.first30.bulk_led.lapse_rate"), 0),
            V("mid.immature.single_led_30d"), V("mid.immature.n")))
    add("Unlinked payments come from bulk files without UUID, worst on Provider A",
        _pct(V("link.BULK_FILE.PROV_A.not_auto_share"), 0),
        "Bulk files via Provider A end unlinked %s of the time (Provider B %s, inbox 0%%, new bulk "
        "template %s). The matcher links %s of unreferenced Provider A payments vs %s on B. Each "
        "manual link costs ~%.0f minutes, 80%% of sessions fall at month-end." % (
            _pct(V("link.BULK_FILE.PROV_A.not_auto_share"), 0), _pct(V("link.BULK_FILE.PROV_B.not_auto_share"), 0),
            _pct(V("link.bulk_file_v2.not_auto_share"), 0), _pct(V("link.matcher_success.PROV_A"), 0),
            _pct(V("link.matcher_success.PROV_B"), 0), V("sessions.minutes_per_payment") or 0))
    add("Rising unlinked share precedes late lapses",
        "%s vs %s" % (_pct(V("mid.survivors150.rising.lapse_rate"), 0), _pct(V("mid.survivors150.flat.lapse_rate"), 0)),
        "Mid companies past day 150 whose unlinked share rose lapse %s vs %s. %s active mid "
        "companies show it now (%s a year of contribution)." % (
            _pct(V("mid.survivors150.rising.lapse_rate"), 0), _pct(V("mid.survivors150.flat.lapse_rate"), 0),
            V("at_stake.mid_rising.n"), _mxn(V("at_stake.mid_rising.annual_contribution"))))
    add("Price is not what drove the mid-size losses",
        "%s of %s" % (V("price.mid.lapsed_last_paid_from_apr2026"), V("price.mid.lapsed_total")),
        "Only %s LAPSED mid company last paid in April 2026 or later; %s left in 2025, before Fintech "
        "A. SPEI fees earned %s against %s of financing fees: the business is credit." % (
            V("price.mid.lapsed_last_paid_from_apr2026"), V("price.mid.lapsed_last_paid_2025"),
            _mxn(V("econ.total.payment_fee_revenue")), _mxn(V("econ.total.financing_fee_revenue"))))
    add("What lapses cost",
        _mxn(V("lost.total.annual")) + "/yr",
        "Pre-lapse run rate of LAPSED companies: mid %s, small %s, offer %s a year (offer %s at list "
        "price). Mid companies are %s of the last 12 months' contribution." % (
            _mxn(V("lost.mid.annual")), _mxn(V("lost.small.annual")), _mxn(V("lost.offer.annual")),
            _mxn(V("lost.offer.annual_list_price")), _pct(V("seg.mid.share_of_contribution_last_12m"), 0)))
    add("The retention investment beats the collections pilot on the same measure",
        "%s vs %s" % (_mxn(V("invest.A.base.net_12m")), _mxn(V("invest.C.base.net_12m"))),
        "12-month incremental contribution minus cost (eng-weeks x 28k + external), base case: A "
        "%s, C %s (low %s vs %s, high %s vs %s). C's month-12 run rate is %s/yr in the base case "
        "because collections replace credit-line financing (1.5%% margin) with a 0.3%% fee; A's is "
        "%s/yr." % (
            _mxn(V("invest.A.base.net_12m")), _mxn(V("invest.C.base.net_12m")),
            _mxn(V("invest.A.low.net_12m")), _mxn(V("invest.C.low.net_12m")),
            _mxn(V("invest.A.high.net_12m")), _mxn(V("invest.C.high.net_12m")),
            _mxn(V("invest.C.base.exit_run_rate")), _mxn(V("invest.A.base.exit_run_rate"))))
    add("No option pays back its engineering inside 12 months; A + F builds the most",
        _mxn(V("invest.package.A+F.base.net_24m")),
        "On the strict 12-month measure every option is negative (A + F %s, D %s, C %s) because "
        "retention value arrives after month 6. Over 24 months only A (alone or with F) turns "
        "positive (A + F %s; D %s, C %s). A + F uses %s of 72 eng-weeks." % (
            _mxn(V("invest.package.A+F.base.net_12m")), _mxn(V("invest.D.base.net_12m")),
            _mxn(V("invest.C.base.net_12m")), _mxn(V("invest.package.A+F.base.net_24m")),
            _mxn(V("invest.package.D.base.net_24m")), _mxn(V("invest.package.C.base.net_24m")),
            V("capacity.A_F.eng_weeks")))
    return F


def key_findings(ds: Dataset) -> List[dict]:
    """[{title, number, detail}] for the web app."""
    return _findings(_build(ds)[0])


def _section_robustness(ctx: Ctx, o: Out):
    """Payback of the bet, and the early-warning model's validation (billpay.risk)."""
    pk = o.tables["investment"]["packages"]
    for name in ("A+F", "C"):
        b = pk[name]["base"]
        per_month = b["exit_run_rate_annual"] / 12.0
        month = None
        if b["net_12m"] >= 0:
            month = 12
        elif per_month > 0:
            m = 12 + (-b["net_12m"]) / per_month
            month = int(m) + 1 if m <= 36 else None
        o.put("invest.package.%s.base.payback_month" % name, month,
              "month (Jul 2026 = 1) when 12m net plus the month-12 run rate turns positive; "
              "None if not within 36 months", "month")
    from .risk import build as risk_build   # lazy: risk imports this module
    m = risk_build(ctx.ds)["model"]
    o.put("risk.auc_test", m["auc_test"], "early-warning model AUC on held-out companies "
          "(first 30 days + signup profile)", "share")
    o.put("risk.auc_segment_baseline", m["auc_segment_baseline"],
          "AUC of the segment-only lapse rate on the same held-out companies", "share")
    o.put("risk.n_test", m["n_test"], "held-out companies used to validate the model")


def decision_snapshot(ds: Dataset) -> dict:
    """Small, structured decision view sourced from the investment model."""
    out, _, _ = _build(ds)
    packages = out.tables["investment"]["packages"]
    capacity = out.tables["investment"]["capacity_plan_A_F"]
    return {
        "financial": {
            "metric": "Contribución incremental menos costo, caso base",
            "horizons": ("12m", "24m"),
            "options": {
                "A+F": {"net_12m": packages["A+F"]["base"]["net_12m"],
                        "net_24m": packages["A+F"]["base"]["net_24m"]},
                "C": {"net_12m": packages["C"]["base"]["net_12m"],
                      "net_24m": packages["C"]["base"]["net_24m"]},
            },
            "assumption_note": (
                "El caso base supone una mejora de retención; es un supuesto por validar, "
                "no un efecto observado."
            ),
        },
        "capacity": {
            "total": capacity["total"],
            "limits": capacity["limits"],
            "plan": capacity["plan"],
            "per_quarter": capacity["per_quarter"],
            "left": capacity["left"],
            "fits": capacity["fits"],
        },
    }


# ---------------------------------------------------------------- build and write

def _build(ds: Dataset):
    ctx = _ctx(ds)
    cached = getattr(ctx, "_built", None)
    if cached is not None:
        return cached
    o = Out()
    _section_dashboard(ctx, o)
    curves = _section_curves(ctx, o)
    _section_offer(ctx, o)
    _section_linking(ctx, o)
    _section_mid(ctx, o)
    _section_price(ctx, o)
    _section_value(ctx, o)
    _section_who_buys(ctx, o)
    _section_investment(ctx, o)
    _section_robustness(ctx, o)
    interviews = _interviews(ctx, o)
    ctx._built = (o, curves, interviews)
    return ctx._built


def _json_default(x):
    if isinstance(x, Decimal):
        return float(x)
    if isinstance(x, (datetime, date)):
        return x.isoformat()
    if isinstance(x, set):
        return sorted(x)
    raise TypeError(type(x).__name__)


def run_analysis(ds: Dataset, out_dir: str) -> List[str]:
    o, curves, interviews = _build(ds)
    os.makedirs(out_dir, exist_ok=True)
    findings = _findings(o)
    doc = {
        "meta": {"now": str(NOW), "data_end": str(DATA_END), "data_folder": ds.folder,
                 "companies": len(ds.companies),
                 "definitions": {
                     "matured": "activated before 8 Jan 2026 (not IMMATURE)",
                     "segment": "offer = FIN0_120; mid = no offer and finance_team_size >= 3; "
                                "small = no offer and finance_team_size <= 2",
                     "lapse_rate": "LAPSED / matured companies of the group",
                     "link_class": "AUTO_CREATE (AUTO within 5 min of creation), AUTO_MATCHER (AUTO "
                                   "later), MANUAL, NEVER; not-auto = MANUAL + NEVER",
                     "workflow": "single-led >= 50% SINGLE; bulk-led >= 30% bulk; inbox-led >= 50% "
                                 "inbox/scheduled; else mixed"}},
        "metrics": o.metrics,
        "tables": o.tables,
        "retention_curves": curves,
        "interviews": interviews,
        "cannot_tell": [{"item": a, "why": b} for a, b in CANNOT_TELL],
        "key_findings": findings,
    }
    paths = []
    p = os.path.join(out_dir, "analysis.json")
    with open(p, "w", encoding="utf-8") as fh:
        json.dump(doc, fh, indent=1, default=_json_default, ensure_ascii=False)
    paths.append(p)
    p = os.path.join(out_dir, "analysis.md")
    with open(p, "w", encoding="utf-8") as fh:
        fh.write(_report_md(o, curves, findings))
    paths.append(p)
    p = os.path.join(out_dir, "interviews.md")
    with open(p, "w", encoding="utf-8") as fh:
        fh.write(_interviews_md(interviews))
    paths.append(p)
    return paths


# ---------------------------------------------------------------- markdown

def _md_table(headers, rows):
    out = ["| " + " | ".join(headers) + " |", "|" + "|".join("---" for _ in headers) + "|"]
    for r in rows:
        out.append("| " + " | ".join("" if x is None else str(x) for x in r) + " |")
    return "\n".join(out)


def _report_md(o: Out, curves, findings) -> str:
    V = lambda k: o.metrics.get(k, {}).get("value")
    T = o.tables
    L = []
    w = L.append
    w("# BillPay analysis (generated)\n")
    w("Generated by `python3 -m billpay analysis`. Every number below is in `analysis.json` under "
      "`metrics.<key>` with a `how` string. Now = %s, data to %s.\n" % (NOW, DATA_END))
    w("## Key findings\n")
    for f in findings:
        w("- **%s** (%s). %s" % (f["title"], f["number"], f["detail"]))
    w("")

    w("## 1. The dashboard, reproduced and corrected\n")
    w("- Dashboard cells reproduced exactly: %s of %s (`dashboard.cells_reproduced`)." % (
        V("dashboard.cells_reproduced"), V("dashboard.cells_total")))
    w("- Inactive (no payment in last 30 days): %s of %s matured = %s (`dashboard.inactive_share`)." % (
        V("dashboard.inactive_30d"), V("dashboard.matured_companies"), _pct(V("dashboard.inactive_share"))))
    w("- Of those: ACTIVE %s (scheduled-only %s, median gap %s days), NOT_DUE %s, "
      "INSUFFICIENT_DATA %s (AUTH_REVOKED %s, AUTH_EXPIRED %s, gaps starting %s), LAPSED %s." % (
          V("dashboard.inactive_by_state.ACTIVE"), V("dashboard.inactive_active_scheduled_only"),
          V("dashboard.inactive_active_median_gap_days"), V("dashboard.inactive_by_state.NOT_DUE"),
          V("dashboard.inactive_by_state.INSUFFICIENT_DATA"), V("insufficient.auth_revoked"),
          V("insufficient.auth_expired"), T.get("insufficient_data_gap_start_month"),
          V("dashboard.inactive_by_state.LAPSED")))
    w("- Real lapse rate: %s (`states.lapse_rate_matured`). NOT_DUE by industry: %s." % (
        _pct(V("states.lapse_rate_matured")), T.get("not_due_by_industry")))
    w("- Rule 2 threshold: %s matured companies paid exactly once since 1 May and are not ACTIVE "
      "(`rule2.paid_once_not_active`; %s LAPSED, %s of them scheduled-only); %s LAPSED companies "
      "paid in the last 30 days (`dashboard.lapsed_paid_last_30d`).\n" % (
          V("rule2.paid_once_not_active"), V("rule2.paid_once_lapsed"),
          V("rule2.paid_once_lapsed_scheduled_only"), V("dashboard.lapsed_paid_last_30d")))
    pl = T["retention_pooled"]
    hdr = ["period"] + ["dashboard avg", "offer 30d", "offer 60d", "no offer 30d", "no offer 60d",
                        "mid 30d", "mid 60d", "small 30d", "small 60d"]
    keys = ["dashboard_average_30d", "offer_30d", "offer_60d", "no_offer_30d", "no_offer_60d",
            "no_offer_mid_30d", "no_offer_mid_60d", "no_offer_small_30d", "no_offer_small_60d"]
    rows = []
    for p in range(1, 18):
        rows.append([p] + [pl.get(k, {}).get(p, "") for k in keys])
    w("Pooled retention (%% of companies; see `retention_curves.definitions`):\n")
    w(_md_table(hdr, rows))
    w("\nThe dashboard average at period p mixes different cohorts: the newest cohort in period 5 is "
      "%s, in period 9 it is %s, so early periods are dominated by the large offer cohorts of "
      "Sep-Dec 2025.\n" % (curves["newest_cohort_in_dashboard_period"].get(5),
                          curves["newest_cohort_in_dashboard_period"].get(9)))

    w("## 2. The FIN0_120 offer\n")
    rows = [
        ["companies", V("offer.n"), V("seg.mid.n") is not None and (V("seg.mid.n") or 0) + (V("seg.small.n") or 0)],
        ["lapse rate", _pct(V("offer.lapse_rate")), _pct(V("no_offer.lapse_rate"))],
        ["finance team = 1", _pct(V("offer.team1_share")), _pct(V("no_offer_matured.team1_share"))],
        ["own-funds account", _pct(V("offer.own_funds_account_share")), _pct(V("no_offer_matured.own_funds_account_share"))],
        ["median credit line", _mxn(V("offer.credit_line_median")), _mxn(V("no_offer_matured.credit_line_median"))],
        ["median volume first 120 days", _mxn(V("offer.first120_volume_median")), _mxn(V("no_offer_matured.first120_volume_median"))],
        ["credit-funded first 120 days (count / amount)",
         "%s / %s" % (_pct(V("offer.first120_credit_share_count"), 0), _pct(V("offer.first120_credit_share_amount"), 0)),
         "%s / %s" % (_pct(V("no_offer_matured.first120_credit_share_count"), 0), _pct(V("no_offer_matured.first120_credit_share_amount"), 0))],
    ]
    w(_md_table(["", "offer", "matured non-offer"], rows))
    w("\n- LAPSED offer companies: %s (%s of all LAPSED); median last payment on day %s; %s within "
      "day 125." % (V("offer.lapsed"), _pct(V("offer.share_of_all_lapsed"), 0),
                    V("offer.lapsed_last_payment_day_median"), _pct(V("offer.lapsed_last_payment_within_125d"), 0)))
    w("- Lapse by finance team in the offer: team 1 %s (n=%s), team 2 %s (n=%s), team >= 3 %s. "
      "Without own-funds account %s, with %s." % (
          _pct(V("offer.team1.lapse_rate"), 0), V("offer.team1.n"), _pct(V("offer.team2.lapse_rate"), 0),
          V("offer.team2.n"), _pct(V("offer.team3plus.lapse_rate"), 0),
          _pct(V("offer.own_funds_N.lapse_rate"), 0), _pct(V("offer.own_funds_Y.lapse_rate"), 0)))
    w("- Finance check: %s free financed payments, %s financed, %s fees not charged, %s cost of funds." % (
        "{:,}".format(V("offer.free_financed_payments") or 0), _mxn(V("offer.free_financed_mxn")),
        _mxn(V("offer.forgone_financing_fees")), _mxn(V("offer.cost_of_funds_free_period"))))
    w("- Contribution of offer companies: %s in offer months, %s after (%s per company-month after)." % (
        _mxn(V("offer.contribution_during_offer_months")), _mxn(V("offer.contribution_after_offer_months")),
        _mxn(V("offer.contribution_per_company_month_after"))))
    w("- Not eligible, same months (ACCOUNTANT, Sep-Dec 2025): lapse %s vs %s for non-offer "
      "companies activated before Sep 2025." % (
          _pct(V("offer.sep_dec_accountant.lapse_rate")), _pct(V("no_offer.before_sep2025.lapse_rate"))))
    w("- Sales + self-serve activations per month: %.1f before, %.1f during the offer, %.1f in 2026 -> "
      "%s of takers look incremental.\n" % (
          V("offer.sales_selfserve_activations_per_month_before") or 0,
          V("offer.sales_selfserve_activations_per_month_during") or 0,
          V("offer.sales_selfserve_activations_per_month_2026") or 0,
          _pct(V("offer.incremental_share_of_takers"), 0)))

    w("## 3. Mid-size companies and linking\n")
    w("Lapse by finance team size (non-offer): %s\n" % ", ".join(
        "%s: %s (n=%s)" % (k, _pct(v["lapse_rate"], 0), v["n"])
        for k, v in T["no_offer_lapse_by_finance_team_size"].items()))
    w("Mid lapse by ERP: %s. By own-funds account: %s.\n" % (
        ", ".join("%s %s (n=%s)" % (k, _pct(v["lapse_rate"], 0), v["n"]) for k, v in T["mid_lapse_by_erp_type"].items()),
        ", ".join("%s %s (n=%s)" % (k, _pct(v["lapse_rate"], 0), v["n"]) for k, v in T["mid_lapse_by_has_own_funds_account"].items())))
    w("### How payments get linked\n")
    rows = [[r["origin"], r["provider"], r["settled"], _pct(r["auto_create_share"]), _pct(r["auto_matcher_share"]),
             _pct(r["manual_share"]), _pct(r["never_share"]), _pct(r["not_auto_share"]),
             _pct(r["matcher_success_on_unreferenced"])] for r in T["link_mix_by_origin_provider"]]
    w(_md_table(["origin", "provider", "settled", "linked at creation", "matcher", "manual", "never",
                 "not auto", "matcher success on unreferenced"], rows))
    w("\nAUTO links at creation land within %s s; matcher links from %s s (`link.*`). Matcher success "
      "on unreferenced SINGLE+BULK payments: Provider A %s, Provider B %s. Manual link median lag "
      "%.1f days. Bulk payments per file %s -> %s; not-auto by file size: %s.\n" % (
          V("link.auto_at_creation_max_seconds"), V("link.auto_matcher_min_seconds"),
          _pct(V("link.matcher_success.PROV_A"), 0), _pct(V("link.matcher_success.PROV_B"), 0),
          V("link.manual_lag_median_days") or 0, V("link.bulk_payments_per_file.first_quarter"),
          V("link.bulk_payments_per_file.last_quarter"),
          ", ".join("%s: %s" % (k, _pct(v["not_auto_share"], 0)) for k, v in T["bulk_not_auto_by_file_size"].items())))
    w("Matching sessions: %s sessions, %s minutes, %s payments linked (%.0f min/payment), %s at "
      "month-end (days 25-4). Estimated customer time linking by hand in Q2 2026: %.0f hours.\n" % (
          V("sessions.n"), "{:,}".format(V("sessions.minutes") or 0), V("sessions.payments_linked"),
          V("sessions.minutes_per_payment") or 0, _pct(V("sessions.month_end_share"), 0),
          V("sessions.customer_hours_q2_2026_est") or 0))
    w("### What precedes a lapse (first 90 days, matured companies)\n")
    rows = []
    for key, d in T["first90_usage_vs_lapse"]["mid"].items():
        rows.append([d["label"], d["n"], _pct(d["lapse_rate"], 0),
                     T["first90_usage_vs_lapse"]["small"][key]["n"], _pct(T["first90_usage_vs_lapse"]["small"][key]["lapse_rate"], 0),
                     T["first90_usage_vs_lapse"]["offer"][key]["n"], _pct(T["first90_usage_vs_lapse"]["offer"][key]["lapse_rate"], 0)])
    w(_md_table(["first 90 days", "mid n", "mid lapse", "small n", "small lapse", "offer n", "offer lapse"], rows))
    w("\nWorkflow (see definitions):\n")
    rows = []
    for s in ("mid", "small", "offer"):
        for days in ("first30", "first90"):
            for k, d in T["workflow_vs_lapse"][s][days].items():
                rows.append([s, days, k, d["n"], _pct(d["lapse_rate"], 0)])
    w(_md_table(["segment", "window", "workflow", "n", "lapse"], rows))
    m = T["mid_first90_mix"]
    w("\nMid first-90-day mix: LAPSED %s SINGLE, bulk with UUID %s; ACTIVE %s SINGLE, bulk with UUID %s. "
      "%s of LAPSED mid were single-led; median last payment day %s.\n" % (
          _pct(V("mid.first90.lapsed.single_share"), 0), _pct(V("mid.first90.lapsed.bulk_uuid_share"), 0),
          _pct(V("mid.first90.active.single_share"), 0), _pct(V("mid.first90.active.bulk_uuid_share"), 0),
          _pct(V("mid.lapsed_single_led_share"), 0), V("mid.lapsed_last_payment_day_median")))
    w("The Provider A caveat resolved: mid companies with >= 20%% of first-90-day payments in "
      "Provider A bulk files lapse %s (n=%s) because they are bulk-led; what predicts lapse is not the "
      "provider but not adopting bulk/inbox (single-led) and, among bulk users, files without UUID "
      "(bulk-led mid: lapse %s with mostly UUID-less files, n=%s, vs %s, n=%s). Provider A matters through the matcher: it links %s of unreferenced "
      "payments vs %s for B.\n" % (
          _pct(V("mid.first90.prov_a_bulk_ge20.lapse_rate"), 0), V("mid.first90.prov_a_bulk_ge20.n"),
          _pct(V("mid.bulk_led.uuid_rarely.lapse_rate"), 0), V("mid.bulk_led.uuid_rarely.n"),
          _pct(V("mid.bulk_led.uuid_mostly.lapse_rate"), 0), V("mid.bulk_led.uuid_mostly.n"),
          _pct(V("link.matcher_success.PROV_A"), 0), _pct(V("link.matcher_success.PROV_B"), 0)))
    w("Late lapses: of %s mid companies still paying after day 150, those whose not-auto share rose "
      "by > 5 points between days 0-90 and 90-180 lapse %s (n=%s) vs %s. %s of %s long-lived mid "
      "lapsers had a higher not-auto share in their last 90 days than in their first.\n" % (
          V("mid.survivors150.n"), _pct(V("mid.survivors150.rising.lapse_rate"), 0),
          V("mid.survivors150.rising.n"), _pct(V("mid.survivors150.flat.lapse_rate"), 0),
          V("mid.long_lived_lapsers.rising_not_auto"), V("mid.long_lived_lapsers.n")))
    w("Today: %s IMMATURE mid companies, %s single-led in their first 30 days, %s of them still "
      "paying in June (list in `tables.mid_immature_single_led_30d`).\n" % (
          V("mid.immature.n"), V("mid.immature.single_led_30d"), V("mid.immature.single_led_30d_paid_in_june")))

    w("## 4. Price\n")
    w("- LAPSED by last payment month and segment: %s." % T["lapsed_last_payment_month_by_segment"])
    w("- Mid: %s of %s last paid from April 2026; %s in 2025. Small: %s of %s. Offer: %s of %s." % (
        V("price.mid.lapsed_last_paid_from_apr2026"), V("price.mid.lapsed_total"), V("price.mid.lapsed_last_paid_2025"),
        V("price.small.lapsed_last_paid_from_apr2026"), V("price.small.lapsed_total"),
        V("price.offer.lapsed_last_paid_from_apr2026"), V("price.offer.lapsed_total")))
    w("- Own-funds share of a stable base's payments: %s before April 2026, %s Apr-Jun 2026 (no "
      "step change yet; LAPSED cannot see May-June departures)." % (
          _pct(V("price.own_funds_share_before_apr2026"), 0), _pct(V("price.own_funds_share_apr_jun2026"), 0)))
    w("- Exit survey trigger reproduced: %s sends to %s companies, %s more than once (Sales: 774 / "
      "521 / 240). %s sends (%s) fired at offer end; %s recipients paid again after the survey; "
      "recipients by state now: %s. 58 answered, anonymously." % (
          V("survey.sends_modelled"), V("survey.companies_modelled"), V("survey.companies_more_than_once"),
          V("survey.sends_at_offer_end"), _pct(V("survey.share_sends_at_offer_end"), 0),
          V("survey.recipients_paid_again"), T.get("survey_recipients_by_state")))
    w("- Revenue: SPEI fees %s, financing fees %s, cost of funds %s, provider cost %s, support %s, "
      "contribution %s (all time).\n" % (
          _mxn(V("econ.total.payment_fee_revenue")), _mxn(V("econ.total.financing_fee_revenue")),
          _mxn(V("econ.total.cost_of_funds")), _mxn(V("econ.total.provider_cost")),
          _mxn(V("econ.total.support_cost")), _mxn(V("econ.total.contribution"))))

    w("## 5. Segments and what lapses cost\n")
    rows = [[r["segment"], r["n"], r["states"], _pct(r["lapse_rate"]), _mxn(r["avg_monthly_contribution_when_active"]),
             _mxn(r["avg_monthly_contribution_active_now_apr_jun"]), _mxn(r["contribution_last_12m"]),
             _pct(r["share_of_contribution_last_12m"], 0), _pct(r["median_billpay_share_3m_active"], 0)]
            for r in T["segment_table"]]
    w(_md_table(["segment", "n", "states", "lapse", "avg month when active", "active now / month",
                 "contribution last 12m", "share", "median BillPay share (active)"], rows))
    lost = T["lost_to_lapsed"]
    w("\nLost to LAPSED (12 x pre-lapse monthly run rate): " + "; ".join(
        "%s %s lapsed, %s/month each, %s/yr (list price %s/yr)" % (
            s, v["lapsed"], _mxn(v["pre_lapse_monthly_rr_mean"]), _mxn(v["annual_lost_actual"]),
            _mxn(v["annual_lost_list_price"])) for s, v in lost.items()) + ". Total %s/yr.\n" % _mxn(V("lost.total.annual")))
    w("At stake: %s ACTIVE mid companies with a rising unlinked share (%s/yr); %s with more than 20%% "
      "unlinked in Apr-Jun (%s/yr).\n" % (
          V("at_stake.mid_rising.n"), _mxn(V("at_stake.mid_rising.annual_contribution")),
          V("at_stake.mid_high.n"), _mxn(V("at_stake.mid_high.annual_contribution"))))

    w("## 6. Investment options on one measure\n")
    inv = T["investment"]
    rows = []
    for k, opt in inv["options"].items():
        c = opt["cases"]
        rows.append([k, opt["name"], opt["eng_weeks"], _mxn(opt["external_mxn"]), _mxn(opt["cost"]),
                     _mxn(c["base"]["incremental_12m"]), _mxn(c["low"]["net_12m"]), _mxn(c["base"]["net_12m"]),
                     _mxn(c["high"]["net_12m"]), _mxn(c["base"]["net_12m_cash"]), _mxn(c["base"]["exit_run_rate_annual"]),
                     _mxn(c["base"]["net_24m"])])
    w(_md_table(["", "option", "eng-wk", "external", "cost", "incr. 12m (base)", "net 12m low",
                 "net 12m BASE", "net 12m high", "net 12m cash (base)", "month-12 run rate/yr (base)",
                 "net 24m (base)"], rows))
    w("\nPackages (base): " + "; ".join("%s net 12m %s, net 24m %s" % (
        k, _mxn(v["base"]["net_12m"]), _mxn(v["base"]["net_24m"])) for k, v in inv["packages"].items()) + ".\n")
    w("Assumptions (marked as such):\n")
    for k, v in inv["assumptions"].items():
        w("- **%s**: %s" % (k, v))
    cap = inv["capacity_plan_A_F"]
    w("\n### Capacity plan, A + F\n")
    rows = []
    for q, d in cap["plan"].items():
        for res, items in d.items():
            for name, val in items.items():
                rows.append([q, res, name, val])
    w(_md_table(["quarter", "resource", "item", "amount"], rows))
    w("\nTotals %s of limits %s; per quarter %s; fits: %s. Left: %s. %s\n" % (
        cap["total"], cap["limits"], cap["per_quarter"], cap["fits"], cap["left"], cap["use_of_what_is_left"]))

    w("## 7. Who buys and uses BillPay\n")
    wb = T["who_buys"]
    rows = [[s, d["n"], _pct(d["lapse_rate"], 0), _pct(d["credit_share_amount"], 0), _mxn(d["median_credit_line"]),
             ", ".join("%s %s" % (k, _pct(v, 0)) for k, v in d["origin_share"].items())] for s, d in wb.items()]
    w(_md_table(["segment", "n", "lapse", "credit-funded (amount)", "median credit line", "payment origin mix"], rows))
    w("\nNon-offer lapse by channel: ACCOUNTANT %s, SALES %s, SELF_SERVE %s. Financing is %s of "
      "revenue.\n" % (_pct(V("who.no_offer.channel.ACCOUNTANT.lapse_rate"), 0),
                     _pct(V("who.no_offer.channel.SALES.lapse_rate"), 0),
                     _pct(V("who.no_offer.channel.SELF_SERVE.lapse_rate"), 0),
                     _pct(V("who.financing_share_of_revenue"), 1)))
    w("## 8. What the data cannot tell you\n")
    for a, b in CANNOT_TELL:
        w("- **%s.** %s" % (a, b))
    w("\nInterviews: see `interviews.md`.\n")
    return "\n".join(L) + "\n"


def _interviews_md(items) -> str:
    L = ["# Interviews E01-E12 against the data (generated)\n",
         "Each interview's company in the packet: what the data shows and whether it supports the "
         "quote. Quotes translated from Spanish. Source: `analysis.json` -> `interviews`.\n"]
    for d in items:
        if not d.get("present"):
            L.append("## %s %s\n\nNot in this dataset.\n" % (d["id"], d["company_id"]))
            continue
        L.append("## %s %s: %s\n" % (d["id"], d["company_id"], d["verdict"]))
        L.append("> %s\n" % d["quote_en"])
        L.append("- Called %s, CS status '%s'. **State %s**, segment %s, offer %s, channel %s, "
                 "%s employees, finance team %s, ERP %s, own-funds account %s, credit line %s." % (
                     d["interview_date"], d["status_when_called"], d["retention_state"], d["segment"],
                     d["offer"] or "none", d["channel"], d["employee_band"], d["finance_team_size"],
                     d["erp_type"], d["own_funds_account"], _mxn(d["credit_line_mxn"])))
        L.append("- Activated %s, %s settled payments, last %s; first-30-day workflow %s. "
                 "billpay_share_3m %s, not_auto_matched_share_3m %s, contribution_3m %s." % (
                     d["activated_at"][:10], d["settled_payments"], d["last_payment"], d["workflow_first30"],
                     _pct(d["billpay_share_3m"], 0), _pct(d["not_auto_matched_share_3m"], 0),
                     _mxn(d["contribution_3m_mxn"])))
        L.append("- Coverage: %s. Obligations: %s. OUTSIDE known via: %s. Matching sessions: %s (%s min)." % (
            "; ".join("%s %s..%s %s %s" % (c["source"], c["from"], c["to"], c["status"], c["reason"] or "")
                      for c in d["coverage"]),
            d["obligation_types"], d["outside_known_via"] or "-", d["matching_sessions"], d["matching_minutes"]))
        rows = []
        for q, v in d["by_quarter"].items():
            rows.append([q, v["payments"], ", ".join("%s %d" % kv for kv in v["origin"].items()),
                         _pct(v["prov_a_share"], 0), _pct(v["own_funds_share"], 0), _pct(v["not_auto_share"], 0),
                         v["bulk_payments_per_file"] or "", _pct(d["billpay_share_by_due_quarter"].get(q), 0)])
        L.append("")
        L.append(_md_table(["quarter", "payments", "origin", "Prov A", "own funds", "not auto",
                            "bulk/file", "BillPay share (due)"], rows))
        L.append("\n**Reading.** %s\n" % d["reading"])
    return "\n".join(L) + "\n"
