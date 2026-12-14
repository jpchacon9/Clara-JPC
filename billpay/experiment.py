"""Reproducible, balanced sample assignment for the retention onboarding test.

The shipped packet is historical. This module builds a sample plan, it does not
claim to have run the intervention or estimate a treatment effect.
"""
import hashlib
import math

from .analysis import Ctx


def _prospective(ctx, months=6):
    """How many new companies a forward-looking test would enroll, and what it can detect.

    New mid-size companies (finance team of 3+, no FIN0_120 offer) activated per month over
    the last `months` complete months of the packet; a quarter of enrollment split in two
    arms; and the minimum detectable difference in 60-day retention at 80% power and 5%
    two-sided significance, using the observed mid-size lapse rate as the baseline.
    """
    stamps = [ctx.C[c]["activated_at"] for c in ctx.ids if ctx.C[c].get("activated_at")]
    if not stamps:
        return None
    last = max(stamps)                 # the packet's last activation month is partial
    y, m = last.year, last.month
    window = []
    for _ in range(months):            # the `months` complete months before the cut month
        m -= 1
        if m == 0:
            y, m = y - 1, 12
        window.append("%04d-%02d" % (y, m))
    counts = {k: 0 for k in window}
    for cid in ctx.ids:
        c = ctx.C[cid]
        at = c.get("activated_at")
        if not at or ctx.seg(cid) != "mid":
            continue
        k = at.strftime("%Y-%m")
        if k in counts:
            counts[k] += 1
    per_month = sum(counts.values()) / float(months)
    quarter = int(round(per_month * 3))
    per_arm = quarter // 2
    # Same baseline as the memo: LAPSED / matured mid companies (seg.mid.lapse_rate).
    matured_mid = [cid for cid in ctx.matured if ctx.seg(cid) == "mid"]
    lapsed = sum(ctx.state(c) == "LAPSED" for c in matured_mid)
    p = lapsed / float(len(matured_mid)) if matured_mid else 0.0
    mde = (1.96 + 0.84) * math.sqrt(2 * p * (1 - p) / per_arm) if per_arm else None
    return {
        "window_months": sorted(window),
        "new_mid_per_month": round(per_month, 1),
        "enrolled_per_quarter": quarter,
        "per_arm": per_arm,
        "baseline_lapse_mid": round(p, 3),
        "min_detectable_pp": round(mde * 100, 1) if mde is not None else None,
        "note": ("A one-quarter cohort only detects a very large retention effect, so the "
                 "primary readout is the leading indicator (share of payments that link by "
                 "themselves, UUID-template adoption) and 60-day retention is tracked for "
                 "two quarters."),
    }


def retention_plan(ds, seed="clara-retention-v1"):
    ctx = Ctx(ds)
    eligible = []
    for cid in ctx.ids:
        if ctx.state(cid) != "IMMATURE" or ctx.team(cid) < 3:
            continue
        if ctx.workflow(ctx.first(cid, 30)) != "single-led":
            continue
        if not any(p["created_at"] and p["created_at"].strftime("%Y-%m") == "2026-06"
                   for p in ctx.settled[cid]):
            continue
        eligible.append(cid)

    # Hash ordering makes the split reproducible while alternation keeps arms
    # within one participant of each other. Use a new seed for a new cohort.
    ordered = sorted(eligible, key=lambda cid: hashlib.sha256(
        (str(seed) + ":" + cid).encode("utf-8")).hexdigest())
    participants = []
    for i, cid in enumerate(ordered):
        company = ctx.C[cid]
        first = ctx.first(cid, 30) or {}
        participants.append({
            "company_id": cid,
            "arm": "treatment" if i % 2 == 0 else "control",
            "activated_at": company["activated_at"].strftime("%Y-%m-%d")
            if company.get("activated_at") else "",
            "finance_team_size": ctx.team(cid),
            "payments_first_30d": first.get("n", 0),
            "single_share_first_30d": round(first.get("single", 0), 3),
            "paid_in_june_2026": True,
        })
    n_treatment = sum(p["arm"] == "treatment" for p in participants)
    n_control = len(participants) - n_treatment
    return {
        "seed": str(seed),
        "historical": True,
        "eligible_count": len(participants),
        "treatment_count": n_treatment,
        "control_count": n_control,
        "difference": abs(n_treatment - n_control),
        "participants": participants,
        "criteria": [
            "IMMATURE at the packet cut",
            "finance team of at least 3",
            "single-led in the first 30 days (at least half of settled payments are SINGLE)",
            "at least one settled payment in June 2026",
        ],
        "warning": "Historical sample plan only. It does not measure the effect of the intervention.",
        "prospective": _prospective(ctx),
    }
