"""Alerts before the next month-end close: the list CS works through this week.

Two kinds, both deterministic and explained:
* EARLY_RISK: a company still in its first six months (IMMATURE) whose early-warning score
  (billpay.risk) is HIGH. Action: the day-30 move to the UUID bulk template or the invoice
  inbox, before it settles into paying one by one.
* FRICTION_RISING: an ACTIVE mid-size company on the CS worklist (billpay.atrisk) whose
  share of payments that do not link by themselves is rising into the close.

Each alert carries the money at stake (expected monthly contribution lost = score x monthly
contribution), a due date (five business days before the close), and the action in words.
A plain-text digest is produced for CS to paste wherever they work; nothing is sent.
"""
from datetime import date, timedelta
from typing import List

from .atrisk import at_risk
from .config import DEFAULT as CFG
from .i18n import translate
from . import risk as risk_mod

HIGH = 0.5


def next_close(cut: date) -> date:
    """Last calendar day of the month after the data cut's month if the cut is in its last
    week, else of the cut's month. Cut 2026-07-05 -> 2026-07-31."""
    first_next = date(cut.year + (cut.month == 12), cut.month % 12 + 1, 1)
    return first_next - timedelta(days=1)


def business_days_before(d: date, n: int) -> date:
    while n:
        d -= timedelta(days=1)
        if d.weekday() < 5:
            n -= 1
    return d


def _monthly_contribution(review_row) -> float:
    v = review_row.contribution_3m_mxn if review_row is not None else None
    try:
        return max(0.0, float(v) / 3.0) if v not in (None, "") else 0.0
    except (TypeError, ValueError):
        return 0.0


def build(ds, ctx=None) -> dict:
    from .analysis import _ctx
    actx = _ctx(ds)
    scores = risk_mod.build(ds)["scores"]
    close = next_close(CFG.data_end.date())
    due = business_days_before(close, 5)
    alerts: List[dict] = []

    # 1) early risk among new companies; their own contribution is young, so use the
    #    average monthly contribution of active companies of the same segment as the stake.
    seg_avg = {}
    for s in ("offer", "mid", "small"):
        vals = [_monthly_contribution(actx.R[c]) for c in actx.ids
                if actx.seg(c) == s and actx.state(c) == "ACTIVE"]
        seg_avg[s] = sum(vals) / len(vals) if vals else 0.0
    for cid, sc in scores.items():
        if sc["state"] != "IMMATURE" or sc["probability"] < HIGH:
            continue
        stake = sc["probability"] * seg_avg[sc["segment"]]
        why_es = "; ".join(d["label"]["es"] for d in sc["drivers"]) or "riesgo alto"
        why_en = "; ".join(d["label"]["en"] for d in sc["drivers"]) or "high risk"
        alerts.append({
            "company_id": cid, "kind": "EARLY_RISK", "probability": sc["probability"],
            "stake_mxn_month": round(stake), "days_since_activation": sc["days_since_activation"],
            "segment": sc["segment"],
            "why": {"es": why_es, "en": why_en},
            "action": {"es": "Llamar esta semana: mover a la plantilla de pago masivo con UUID "
                             "(BULK_FILE_V2) o a la bandeja de facturas, antes de que se acostumbre "
                             "a pagar uno por uno.",
                       "en": "Call this week: move it to the UUID bulk template (BULK_FILE_V2) "
                             "or the invoice inbox before it settles into paying one by one."},
        })

    # 2) friction rising into the close (the CS worklist)
    for row in at_risk(ds, ctx=ctx):
        sc = scores.get(row["company_id"]) or {}
        p = sc.get("probability", 0.0)
        monthly = _monthly_contribution(actx.R.get(row["company_id"]))
        alerts.append({
            "company_id": row["company_id"], "kind": "FRICTION_RISING", "probability": p,
            "stake_mxn_month": round(max(p, 0.1) * monthly),
            "days_since_activation": sc.get("days_since_activation"),
            "segment": actx.seg(row["company_id"]),
            "why": {"es": translate(row["risk_flags"], "es"), "en": row["risk_flags"]},
            "action": {"es": translate(row["suggested_action"], "es"), "en": row["suggested_action"]},
            "minutes_manual_month": row.get("est_minutes_month"),
        })

    alerts.sort(key=lambda a: (-a["stake_mxn_month"], a["company_id"]))
    for i, a in enumerate(alerts, 1):
        a["rank"] = i
        a["due"] = due.isoformat()
    return {"close": close.isoformat(), "due": due.isoformat(), "threshold": HIGH,
            "counts": {"EARLY_RISK": sum(a["kind"] == "EARLY_RISK" for a in alerts),
                       "FRICTION_RISING": sum(a["kind"] == "FRICTION_RISING" for a in alerts)},
            "stake_mxn_month_total": sum(a["stake_mxn_month"] for a in alerts),
            "alerts": alerts}


def digest(result: dict, lang: str = "es", top: int = 10) -> str:
    """Plain text for CS to paste in a channel or an email. Nothing is sent from here."""
    es = lang != "en"
    lines = [("Alertas antes del cierre del %s (hacer antes del %s)" if es else
              "Alerts before the %s close (act by %s)") % (result["close"], result["due"]), ""]
    kind = {"EARLY_RISK": "Riesgo temprano" if es else "Early risk",
            "FRICTION_RISING": "Fricción en aumento" if es else "Friction rising"}
    for a in result["alerts"][:top]:
        lines.append("%d. %s · %s · MXN %s/%s · %s %.0f%%" % (
            a["rank"], a["company_id"], kind[a["kind"]], "{:,}".format(a["stake_mxn_month"]),
            "mes" if es else "month", "riesgo" if es else "risk", a["probability"] * 100))
        lines.append("   %s %s" % ("Por qué:" if es else "Why:", a["why"]["es" if es else "en"]))
        lines.append("   %s %s" % ("Acción:" if es else "Action:", a["action"]["es" if es else "en"]))
    rest = len(result["alerts"]) - top
    if rest > 0:
        lines.append("")
        lines.append(("…y %d más en la app (Riesgo y alertas)." if es else
                      "…and %d more in the app (Risk and alerts).") % rest)
    return "\n".join(lines)
