"""Decision simulator: A + F (retention) vs C (collections pilot), same financial measure.

It reuses the investment model of the memo (billpay.analysis._section_investment, base
case) with its inputs exposed, so a product lead can ask "what if A only cuts lapse by half"
or "what if collections does not cannibalise credit" and see both options move.

Same measure for both: incremental contribution Jul 2026 - Jun 2027 minus
(engineering weeks x MXN 28,000 + external budget). The 24-month view adds one year at the
month-12 run rate. A test pins that the defaults reproduce the memo's numbers exactly.
"""
from typing import Dict

from .analysis import (COST_OF_FUNDS, ENG_WEEK_MXN, FIN_FEE, SPEI_FEE, _build,
                       _cohorts_after, _months_saved)

COSTS = {"A": (24, 180000), "F": (8, 40000), "C": (16, 150000)}   # eng-weeks, external MXN (Annex 7)

# name -> (default getter key or literal, min, max, step, label es, label en, unit)
LEVERS = {
    "a_lapse_cut": ("Baja de la pérdida en medianas nuevas", "Lapse cut in new mid companies", "pp"),
    "a_ship_month": ("Mes en que sale A", "Month A ships", "month"),
    "a_capture": ("Parte de las cuentas en riesgo que A retiene", "Share of at-risk accounts A keeps", "share"),
    "a_eng_weeks": ("Semanas de ingeniería de A", "A engineering weeks", "weeks"),
    "f_conversion": ("Conversión a archivo masivo por el experimento F", "F: conversion to bulk", "share"),
    "c_run_rate": ("Cobranza mensual al régimen (MXN)", "Collections per month at run rate (MXN)", "MXN"),
    "c_fee": ("Comisión de cobranza", "Collections fee", "share"),
    "c_cannibal": ("Parte del cobro que reemplaza crédito", "Share of collections replacing credit", "share"),
    "c_eng_weeks": ("Semanas de ingeniería de C", "C engineering weeks", "weeks"),
}


def _inputs(ds) -> Dict[str, float]:
    o = _build(ds)[0]
    V = o.v
    return {
        "rr_mid": V("mid.active_rr_months4_12") or 0,
        "new_mid": V("flow.new_mid_per_month") or 0,
        "mid_lapse": V("seg.mid.lapse_rate") or 0,
        "low_unl": V("mid.first90.not_auto_lt10.lapse_rate") or 0,
        "rising_n": V("at_stake.mid_rising.n") or 0,
        "rising_rr": V("at_stake.mid_rising.monthly_per_company") or 0,
        "haz_gap": (V("mid.survivors150.rising.lapse_rate") or 0)
        - (V("mid.survivors150.flat.lapse_rate") or 0),
        "avg_pay": V("econ.avg_payment_mxn") or 1,
        "credit_share": V("econ.no_offer_credit_share_amount") or 0,
        "flagged_rate": (V("mid.first30.single_led.n") or 0) / float(V("seg.mid.n") or 1),
        "sl": V("mid.first30.single_led.lapse_rate") or 0,
        "bl": V("mid.first30.bulk_led.lapse_rate") or 0,
    }


def defaults(ds) -> Dict[str, float]:
    k = _inputs(ds)
    return {
        "a_lapse_cut": round(k["mid_lapse"] - k["low_unl"], 4),
        "a_ship_month": 3,
        "a_capture": 0.5,
        "a_eng_weeks": COSTS["A"][0],
        "f_conversion": 0.0,
        "c_run_rate": 9e6,
        "c_fee": 0.003,
        "c_cannibal": round(k["credit_share"] * 0.75, 4),
        "c_eng_weeks": COSTS["C"][0],
    }


BOUNDS = {
    "a_lapse_cut": (0.0, 0.40), "a_ship_month": (1, 12), "a_capture": (0.0, 1.0),
    "a_eng_weeks": (4, 60), "f_conversion": (0.0, 1.0), "c_run_rate": (0.0, 50e6),
    "c_fee": (0.0, 0.02), "c_cannibal": (0.0, 1.0), "c_eng_weeks": (4, 60),
}


def _clamp(name, value):
    lo, hi = BOUNDS[name]
    v = min(hi, max(lo, float(value)))
    return int(round(v)) if name in ("a_ship_month", "a_eng_weeks", "c_eng_weeks") else v


def _payback_month(net_12m, exit_rr):
    """Month (from Jul 2026 = 1) when the cumulative result turns positive, if within 36."""
    if net_12m >= 0:
        return 12   # or earlier; the model is not monthly inside the first year
    per_month = exit_rr / 12.0
    if per_month <= 0:
        return None
    m = 12 + (-net_12m) / per_month
    return int(m) + 1 if m <= 36 else None


def simulate(ds, levers: Dict[str, float] = None) -> dict:
    d = defaults(ds)
    p = dict(d)
    for k, v in (levers or {}).items():
        if k in BOUNDS:
            try:
                p[k] = _clamp(k, v)
            except (TypeError, ValueError):
                pass
    k = _inputs(ds)

    # A (memo base case with the levers)
    ship, delta = int(p["a_ship_month"]), p["a_lapse_cut"]
    a_new = k["new_mid"] * _months_saved(ship) * delta * k["rr_mid"]
    a_risk = k["rising_n"] * k["haz_gap"] * p["a_capture"] * k["rising_rr"] * (12 - ship) / 2.0
    a_exit = 12 * (k["new_mid"] * _cohorts_after(ship) * delta * k["rr_mid"]
                   + k["rising_n"] * k["haz_gap"] * p["a_capture"] * k["rising_rr"])
    a_cost = p["a_eng_weeks"] * ENG_WEEK_MXN + COSTS["A"][1]
    # F
    treated = k["new_mid"] * k["flagged_rate"] * 0.5
    f_inc = treated * _months_saved(2) * p["f_conversion"] * (k["sl"] - k["bl"]) * k["rr_mid"]
    f_exit = 12 * treated * _cohorts_after(2) * p["f_conversion"] * (k["sl"] - k["bl"]) * k["rr_mid"]
    f_cost = COSTS["F"][0] * ENG_WEEK_MXN + COSTS["F"][1]
    # C (memo base case: ships month 3, ramps by month 6)
    ramp = {4: 1 / 3.0, 5: 2 / 3.0}
    coll = sum(p["c_run_rate"] * (ramp.get(m, 1.0) if m >= 4 else 0.0) for m in range(1, 13))
    new_to_bp = 0.25
    c_fee = coll * p["c_fee"]
    c_spei = coll / k["avg_pay"] * new_to_bp * (SPEI_FEE - 3.25)
    c_cann = coll * p["c_cannibal"] * (FIN_FEE - COST_OF_FUNDS)
    c_inc = c_fee + c_spei - c_cann
    c_exit = 12 * p["c_run_rate"] * (p["c_fee"] + new_to_bp * (SPEI_FEE - 3.25) / k["avg_pay"]
                                     - p["c_cannibal"] * (FIN_FEE - COST_OF_FUNDS))
    c_cost = p["c_eng_weeks"] * ENG_WEEK_MXN + COSTS["C"][1]

    def option(inc, exit_rr, cost, eng, parts):
        net12 = inc - cost
        return {"incremental_12m": round(inc), "cost": round(cost), "net_12m": round(net12),
                "net_24m": round(inc + exit_rr - cost), "exit_run_rate_annual": round(exit_rr),
                "payback_month": _payback_month(net12, exit_rr), "eng_weeks": eng,
                "parts": {kk: round(vv) for kk, vv in parts.items()},
                # From month 12 on, the result moves at the month-12 run rate (the model is
                # a 12-month total, not monthly, inside the first year).
                "trajectory": [{"month": mm, "net": round(net12 + (mm - 12) * exit_rr / 12.0)}
                               for mm in range(12, 37)]}

    af = option(a_new + a_risk + f_inc, a_exit + f_exit, a_cost + f_cost,
                p["a_eng_weeks"] + COSTS["F"][0],
                {"new_mid_kept": a_new, "at_risk_kept": a_risk, "experiment": f_inc})
    c = option(c_inc, c_exit, c_cost, p["c_eng_weeks"],
               {"collection_fees": c_fee, "spei_fees": c_spei, "credit_margin_lost": -c_cann})
    better12 = "A+F" if af["net_12m"] >= c["net_12m"] else "C"
    better24 = "A+F" if af["net_24m"] >= c["net_24m"] else "C"
    eng_total = af["eng_weeks"] + c["eng_weeks"]
    return {
        "levers": p, "defaults": d, "bounds": BOUNDS,
        "labels": {kk: {"es": v[0], "en": v[1], "unit": v[2]} for kk, v in LEVERS.items()},
        "options": {"A+F": af, "C": c},
        "better_12m": better12, "better_24m": better24,
        "capacity": {"eng_weeks_A_F": af["eng_weeks"], "eng_weeks_both": eng_total, "limit": 72,
                     "both_fit": eng_total <= 72},
        "measure": "incremental contribution Jul 2026-Jun 2027 minus (eng-weeks x 28,000 + "
                   "external budget); 24m adds one year at the month-12 run rate",
    }
