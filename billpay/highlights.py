"""Panorama highlights: the case's findings as slides, sliced by segment.

Every number comes from the same code as the memo (analysis metrics, the tripwires, the
simulator) or is recomputed here for the chosen segment with the same rules. Nothing here
changes the five graded columns.

Segments: all, offer (FIN0_120), mid (finance team 3+, no offer), small (team 1-2, no offer).
Slides marked live=True are recomputed for the segment; the rest describe the whole
portfolio and say so.
"""
import logging
from collections import Counter
from datetime import datetime, timedelta

from .analysis import DATA_END, _build, _ctx
from .config import DEFAULT

SEGMENTS = ("all", "offer", "mid", "small")
SEG_LABEL = {
    "es": {"all": "Toda la cartera", "offer": "Oferta FIN0_120", "mid": "Medianas", "small": "Pequeñas"},
    "en": {"all": "Whole portfolio", "offer": "FIN0_120 offer", "mid": "Mid-size", "small": "Small"},
}
Q2 = ("2026-04", "2026-05", "2026-06")


def _r(x, n=4):
    return None if x is None else round(x, n)


def _div(a, b):
    return a / b if b else None


def _in_seg(ctx, c, seg):
    return seg == "all" or ctx.seg(c) == seg


def _inactive(ctx, cs):
    cut = DATA_END - timedelta(days=30)
    return [c for c in cs if not any(p["created_at"] >= cut for p in ctx.settled[c])]


def kpis(ds, seg):
    ctx = _ctx(ds)
    cs = [c for c in ctx.ids if _in_seg(ctx, c, seg)]
    mature = [c for c in cs if ctx.state(c) != "IMMATURE"]
    lapsed = [c for c in mature if ctx.state(c) == "LAPSED"]
    inactive = _inactive(ctx, mature)
    q2 = [p for c in cs for p in ctx.settled[c] if p["created_at"].strftime("%Y-%m") in Q2]
    q2_na = sum(ctx.link[p["payment_id"]] in ("MANUAL", "NEVER") for p in q2)
    ids = set(cs)
    minutes = sum(int(s["minutes"] or 0) for s in ds.matching_sessions
                  if s["company_id"] in ids and s["started_at"].strftime("%Y-%m") in Q2)
    contrib = sum(float(ctx.R[c].contribution_3m_mxn or 0) for c in cs)
    return {
        "companies": len(cs),
        "matured": len(mature),
        "lapsed": len(lapsed),
        "lapse_rate": _r(_div(len(lapsed), len(mature))),
        "inactive_30d": len(inactive),
        "inactive_rate": _r(_div(len(inactive), len(mature))),
        "false_alarms": len(inactive) - sum(ctx.state(c) == "LAPSED" for c in inactive),
        "q2_payments": len(q2),
        "q2_not_auto_share": _r(_div(q2_na, len(q2))),
        "manual_hours_month": round(minutes / 60 / 3),
        "contribution_3m": round(contrib),
    }


def _friction(ctx, seg):
    """Lapse rate by first-90-day not-auto share, matured companies of the segment."""
    out = []
    buckets = (("<10%", lambda v: v < 0.10), ("10–20%", lambda v: 0.10 <= v <= 0.20),
               (">20%", lambda v: v > 0.20))
    # LAPSED only by the payment threshold (they paid since 1 May) have no known outcome yet.
    f90 = {c: ctx.first(c, 90) for c in ctx.matured if _in_seg(ctx, c, seg)
           and not ctx.lapsed_by_threshold(c)}
    for label, pred in buckets:
        cs = [c for c, f in f90.items() if f is not None and pred(f["not_auto"])]
        lap = sum(ctx.state(c) == "LAPSED" for c in cs)
        out.append({"label": label, "value": _r(_div(lap, len(cs))), "n": len(cs)})
    return out


def _inactive_split(ctx, seg):
    mature = [c for c in ctx.matured if _in_seg(ctx, c, seg)]
    b = Counter(ctx.state(c) for c in _inactive(ctx, mature))
    return [("ACTIVE", b.get("ACTIVE", 0)), ("NOT_DUE", b.get("NOT_DUE", 0)),
            ("INSUFFICIENT_DATA", b.get("INSUFFICIENT_DATA", 0)), ("LAPSED", b.get("LAPSED", 0))]


def _alarm_body(ctx, seg, L):
    mature = [c for c in ctx.matured if _in_seg(ctx, c, seg)]
    thr = [c for c in mature if ctx.lapsed_by_threshold(c)]
    if DEFAULT.active_min_payments <= 1 or not mature:
        return L("Sin pago en 30 días no es abandono: unas pagan cada dos meses, otras no tenían nada que pagar y otras perdieron la conexión con el SAT.",
                 "No payment in 30 days is not churn: some pay every other month, some had nothing due, some lost their SAT connection.")
    recent = len(thr) - sum(1 for c in thr if c in set(_inactive(ctx, thr)))
    bim = sum(1 for c in thr if all(p["origin"] == "SCHEDULED" for p in ctx.settled[c]))
    exits = sum(1 for c in mature if ctx.exited(c))
    base = L("Sin pago en 30 días no siempre es abandono: unas no tenían nada que pagar y otras perdieron la conexión con el SAT.",
             "No payment in 30 days is not always churn: some had nothing due, some lost their SAT connection.")
    if not thr:
        return base
    return base + " " + L(
        "Con la regla de %d pagos, %d LAPSED sí pagaron desde el 1 de mayo (%d de ellas RCV/INFONAVIT cada dos meses%s); sin ellas, la pérdida es %s."
        % (DEFAULT.active_min_payments, len(thr), bim,
           "; %d pagaron en los últimos 30 días y no están en la barra" % recent if recent else "",
           _pct(_div(exits, len(mature)), 1)),
        "Under the %d-payment rule, %d LAPSED did pay since 1 May (%d of them RCV/INFONAVIT every other month%s); without them, the loss is %s."
        % (DEFAULT.active_min_payments, len(thr), bim,
           "; %d paid in the last 30 days and are not in the bar" % recent if recent else "",
           _pct(_div(exits, len(mature)), 1)))


def _pct(v, d=0):
    return "—" if v is None else ("%." + str(d) + "f%%") % (v * 100)


def _mxn_short(v):
    s = "−" if v < 0 else ""
    v = abs(v)
    if v >= 1e6:
        return "%sMXN %.2fM" % (s, v / 1e6)
    return "%sMXN %dk" % (s, round(v / 1e3))


def _safe(make, n):
    """Build one slide. A slide that this packet cannot support (a segment or offer it does
    not have) is left out, so the Panorama still opens on data the app has never seen."""
    try:
        return make()
    except Exception as e:  # noqa: BLE001 - any gap in an unseen packet only drops that slide
        logging.getLogger(__name__).warning("highlight %d left out: %s", n, type(e).__name__)
        return None


def build(ds, seg="all", lang="es"):
    if seg not in SEGMENTS:
        seg = "all"
    en = lang == "en"
    L = (lambda es, e: e) if en else (lambda es, e: es)
    ctx = _ctx(ds)
    V = _build(ds)[0].v
    k = kpis(ds, seg)
    seg_name = SEG_LABEL["en" if en else "es"][seg]
    whole = L("Toda la cartera", "Whole portfolio")

    # 1. The dashboard alarm, for this segment
    def _slide1():
        split = _inactive_split(ctx, seg)
        names = {"ACTIVE": L("Siguen activas", "Still active"), "NOT_DUE": L("Sin vencimientos", "Nothing due"),
                 "INSUFFICIENT_DATA": L("Clara no las ve", "Clara can't see them"),
                 "LAPSED": L("Pérdida (LAPSED)", "Lapsed")}
        return {
            "id": "alarm", "live": True, "tab": "review",
            "kicker": L("El tablero exagera", "The dashboard overstates it"),
            "value": _pct(k["lapse_rate"], 1),
            "value_note": L("pérdida (LAPSED) · el tablero dice %s" % _pct(k["inactive_rate"], 1),
                            "lapse (LAPSED) · the dashboard says %s" % _pct(k["inactive_rate"], 1)),
            "title": L("%d de %d “inactivas” no se fueron." % (k["false_alarms"], k["inactive_30d"]),
                       "%d of %d “inactive” companies did not leave." % (k["false_alarms"], k["inactive_30d"])),
            "body": _alarm_body(ctx, seg, L),
            "chart": {"type": "hbars", "unit": "count", "bars": [
                {"label": names[s], "value": v, "state": s, "accent": s == "LAPSED"} for s, v in split]},
        }
    s1 = _safe(_slide1, 1)

    # 2. The month-5 drop is the offer
    def _slide2():
        return {
            "id": "offer", "live": False, "scope": whole, "tab": "overview", "anchor": "curve",
            "kicker": L("La caída del mes 5", "The month-5 drop"),
            "value": "%s vs %s" % (_pct(V("offer.lapse_rate")), _pct(V("no_offer.lapse_rate"))),
            "value_note": L("pérdida con oferta FIN0_120 vs sin oferta", "loss with the FIN0_120 offer vs without"),
            "title": L("La caída coincide con el fin de la oferta, no con el producto.", "The drop lines up with the offer ending, not the product."),
            "body": L("La oferta termina el día %d; las que se fueron pagaron por última vez, en mediana, el día %d. Las referidas por contador en los mismos meses, sin oferta, pierden %s."
                      % (V("offer.days_activation_to_offer_end"), V("offer.lapsed_last_payment_day_median"), _pct(V("offer.sep_dec_accountant.lapse_rate"))),
                      "The offer ends on day %d; the leavers' median last payment is day %d. Accountant referrals in the same months, without the offer, lose %s."
                      % (V("offer.days_activation_to_offer_end"), V("offer.lapsed_last_payment_day_median"), _pct(V("offer.sep_dec_accountant.lapse_rate")))),
            "chart": {"type": "bars", "unit": "pct", "bars": [
                {"label": L("Con oferta", "With offer"), "value": V("offer.lapse_rate"), "accent": True},
                {"label": L("Contador, mismos meses", "Accountant, same months"), "value": V("offer.sep_dec_accountant.lapse_rate")},
                {"label": L("Sin oferta", "No offer"), "value": V("no_offer.lapse_rate")}]},
        }
    s2 = _safe(_slide2, 2)

    # 3. What the offer cost
    def _slide3():
        return {
            "id": "offer_cost", "live": False, "scope": whole, "tab": "decision",
            "kicker": L("Lo que costó la oferta", "What the offer cost"),
            "value": _mxn_short(V("offer.contribution_during_offer_months")),
            "value_note": L("contribución de la cohorte durante la oferta", "the cohort's contribution during the offer"),
            "title": L("Se regaló el financiamiento, que es el negocio.", "It gave away financing, which is the business."),
            "body": L("El financiamiento es %s del ingreso de BillPay; la comisión SPEI casi no pesa. La oferta dejó de cobrar %s en comisiones de financiamiento."
                      % (_pct(V("who.financing_share_of_revenue")), _mxn_short(V("offer.forgone_financing_fees"))),
                      "Financing is %s of BillPay revenue; the SPEI fee barely counts. The offer gave up %s in financing fees."
                      % (_pct(V("who.financing_share_of_revenue")), _mxn_short(V("offer.forgone_financing_fees")))),
            "chart": {"type": "bars", "unit": "mxn", "bars": [
                {"label": L("Durante la oferta", "During the offer"), "value": V("offer.contribution_during_offer_months"), "accent": True},
                {"label": L("Después", "After"), "value": V("offer.contribution_after_offer_months")}]},
        }
    s3 = _safe(_slide3, 3)

    # 4. Mid-size companies are the expensive loss
    def _slide4():
        segs = [("offer", V("seg.offer.lapse_rate"), V("seg.offer.avg_monthly_contribution_when_active")),
                ("mid", V("seg.mid.lapse_rate"), V("seg.mid.avg_monthly_contribution_when_active")),
                ("small", V("seg.small.lapse_rate"), V("seg.small.avg_monthly_contribution_when_active"))]
        lab = SEG_LABEL["en" if en else "es"]
        return {
            "id": "mid", "live": False, "scope": whole, "tab": "atrisk", "highlight": seg,
            "kicker": L("La pérdida cara", "The expensive loss"),
            "value": "MXN %s" % format(int(V("seg.mid.avg_monthly_contribution_when_active")), ","),
            "value_note": L("al mes vale una mediana activa · una de la oferta, MXN %s" % format(int(V("seg.offer.avg_monthly_contribution_when_active")), ","),
                            "a month per active mid company · an offer one, MXN %s" % format(int(V("seg.offer.avg_monthly_contribution_when_active")), ",")),
            "title": L("Las medianas pierden %s; las pequeñas, %s." % (_pct(V("seg.mid.lapse_rate")), _pct(V("seg.small.lapse_rate"))),
                       "Mid-size companies lose %s; small ones %s." % (_pct(V("seg.mid.lapse_rate")), _pct(V("seg.small.lapse_rate")))),
            "body": L("Las medianas son %s de la contribución de los últimos 12 meses. Cada una que se va pesa varias veces más que una de la oferta."
                      % _pct(V("seg.mid.share_of_contribution_last_12m")),
                      "Mid-size companies are %s of the last 12 months' contribution. Each one that leaves weighs several times an offer company."
                      % _pct(V("seg.mid.share_of_contribution_last_12m"))),
            "chart": {"type": "bars", "unit": "pct", "bars": [
                {"label": lab[s], "value": r, "accent": s == seg or (seg == "all" and s == "mid"),
                 "title": L("%s · MXN %s al mes" % (_pct(r), format(int(m), ",")), "%s · MXN %s a month" % (_pct(r), format(int(m), ",")))}
                for s, r, m in segs]},
        }
    s4 = _safe(_slide4, 4)

    # 5. Friction predicts leaving (live)
    def _slide5():
        fr = _friction(ctx, seg)
        top = fr[-1]["value"]
        return {
            "id": "friction", "live": True, "tab": "risk",
            "kicker": L("La fricción avisa", "Friction warns first"),
            "value": _pct(top),
            "value_note": L("se va si más de 20% de sus pagos no se ligó solo en sus primeros 90 días",
                            "leave when over 20% of their payments did not link on their own in the first 90 days"),
            "title": L("Los pagos sin ligar llegan antes que la baja.", "Unlinked payments come before the exit."),
            "body": L("Cada barra es la pérdida de un grupo, según cuántos de sus pagos tuvieron que ligarse a mano o nunca se ligaron en sus primeros 90 días.",
                      "Each bar is a group's loss, by how many of its payments had to be linked by hand, or never were, in the first 90 days."),
            "chart": {"type": "bars", "unit": "pct", "xname": L("Pagos sin ligar solos, primeros 90 días", "Payments not linked on their own, first 90 days"),
                      "bars": [{"label": b["label"], "value": b["value"] or 0, "accent": i == 2,
                                "title": "%s · n = %d" % (_pct(b["value"], 1), b["n"])} for i, b in enumerate(fr)]},
        }
    s5 = _safe(_slide5, 5)

    # 6. The channel explains the friction
    def _slide6():
        ch = [(L("Masivo · Proveedor A", "Bulk · Provider A"), V("link.BULK_FILE.PROV_A.not_auto_share"), True),
              (L("Masivo · Proveedor B", "Bulk · Provider B"), V("link.BULK_FILE.PROV_B.not_auto_share"), False),
              (L("Individual · Proveedor A", "Single · Provider A"), V("link.SINGLE.PROV_A.not_auto_share"), False),
              (L("Plantilla con UUID", "UUID template"), V("link.bulk_file_v2.not_auto_share"), False),
              (L("Bandeja de facturas", "Invoice inbox"), V("link.INVOICES_MODULE.PROV_A.not_auto_share"), False)]
        return {
            "id": "channel", "live": False, "scope": whole, "tab": "incident",
            "kicker": L("Dónde nace", "Where it starts"),
            "value": _pct(V("link.BULK_FILE.PROV_A.not_auto_share")),
            "value_note": L("de los pagos masivos por Proveedor A no se liga solo", "of Provider A bulk payments do not link on their own"),
            "title": L("El matcher intenta una vez, antes de que llegue el detalle.", "The matcher tries once, before the detail arrives."),
            "body": L("Proveedor A manda el detalle de cada transferencia al día siguiente. Con la plantilla que pide el UUID, solo %s queda sin ligar."
                      % _pct(V("link.bulk_file_v2.not_auto_share"), 1),
                      "Provider A sends each transfer's detail the next day. With the template that asks for the UUID, only %s stays unlinked."
                      % _pct(V("link.bulk_file_v2.not_auto_share"), 1)),
            "chart": {"type": "hbars", "unit": "pct", "bars": [
                {"label": a, "value": b or 0, "accent": c} for a, b, c in ch]},
        }
    s6 = _safe(_slide6, 6)

    # 7. The manual work
    def _slide7():
        from .tripwires import build as tripwires
        tw = {s["id"]: s for s in tripwires(ds)["signals"]}
        mins = tw["manual_minutes"]["series"]
        june_h = round((mins[-1]["value"] or 0) / 60)
        return {
            "id": "manual", "live": False, "scope": whole, "tab": "tripwires",
            "kicker": L("El costo para el cliente", "The cost to the customer"),
            "value": L("%d h" % june_h, "%d h" % june_h),
            "value_note": L("ligando pagos a mano en junio", "linking payments by hand in June"),
            "title": L("Cada pago ligado a mano cuesta ~%d minutos." % round(V("sessions.minutes_per_payment")),
                       "Each payment linked by hand costs ~%d minutes." % round(V("sessions.minutes_per_payment"))),
            "body": L("%s de ese trabajo cae en el cierre de mes, justo cuando el equipo de finanzas tiene menos tiempo." % _pct(V("sessions.month_end_share")),
                      "%s of that work lands at month-end close, when the finance team has the least time." % _pct(V("sessions.month_end_share"))),
            "chart": {"type": "spark", "unit": "hours", "points": [
                {"month": p["month"], "value": round((p["value"] or 0) / 60)} for p in mins]},
        }
    s7 = _safe(_slide7, 7)

    # 8. Price does not explain it
    def _slide8():
        from .tripwires import build as tripwires
        tw = {s["id"]: s for s in tripwires(ds)["signals"]}
        own = tw["own_funds_share"]["series"]
        return {
            "id": "price", "live": False, "scope": whole, "tab": "tripwires",
            "kicker": L("¿Es el precio?", "Is it price?"),
            "value": L("No", "No"),
            "value_note": L("pago con fondos propios: %s antes de abril, %s después" % (_pct(V("price.own_funds_share_before_apr2026"), 1), _pct(V("price.own_funds_share_apr_jun2026"), 1)),
                            "own-funds payments: %s before April, %s after" % (_pct(V("price.own_funds_share_before_apr2026"), 1), _pct(V("price.own_funds_share_apr_jun2026"), 1))),
            "title": L("Cuando Fintech A dejó de cobrar, nadie se fue.", "When Fintech A went free, nobody left."),
            "body": L("Si el precio del SPEI pesara, los pagos con fondos propios habrían caído desde abril. No cayeron, y las bajas no se juntan después de esa fecha%s."
                      % (" (cuenta las que no pagan desde el 1 de mayo, no las LAPSED solo por la regla de %d pagos)" % DEFAULT.active_min_payments
                         if DEFAULT.active_min_payments > 1 else ""),
                      "If the SPEI price mattered, own-funds payments would have dropped from April. They did not, and exits do not bunch after that date%s."
                      % (" (it counts those with no payment since 1 May, not those LAPSED only by the %d-payment rule)" % DEFAULT.active_min_payments
                         if DEFAULT.active_min_payments > 1 else "")),
            "chart": {"type": "spark", "unit": "pct", "points": own},
        }
    s8 = _safe(_slide8, 8)

    # 9. The bet
    def _slide9():
        from .simulator import simulate
        sim = simulate(ds)
        af, c = sim["options"]["A+F"], sim["options"]["C"]
        return {
            "id": "bet", "live": False, "scope": whole, "tab": "decision",
            "kicker": L("La apuesta", "The bet"),
            "value": L("Mes %s" % af["payback_month"], "Month %s" % af["payback_month"]) if af["payback_month"] else "—",
            "value_note": L("en que A + F se paga · cobranza no se paga en 36 meses",
                            "when A + F pays back · collections does not within 36 months"),
            "title": L("Ligar cada pago y medirlo, no regalar crédito.", "Link every payment and measure it; don't give credit away."),
            "body": L("A + F caben en %d de las 72 semanas de ingeniería. La misma medida para las dos opciones: contribución incremental menos costo."
                      % af["eng_weeks"], "A + F fit in %d of the 72 engineering weeks. The same measure for both options: incremental contribution minus cost." % af["eng_weeks"]),
            "chart": {"type": "trajectory", "options": [
                {"name": "A + F", "points": af["trajectory"], "payback": af["payback_month"], "color": "accent"},
                {"name": L("C · Cobranza", "C · Collections"), "points": c["trajectory"], "payback": c["payback_month"], "color": "#f28b82"}]},
        }
    s9 = _safe(_slide9, 9)

    slides = [s for s in (s1, s2, s3, s4, s5, s6, s7, s8, s9) if s]
    return {
        "segment": seg, "segment_label": seg_name,
        "segments": [{"id": s, "label": SEG_LABEL["en" if en else "es"][s],
                      "n": sum(1 for c in ctx.ids if _in_seg(ctx, c, s))} for s in SEGMENTS],
        "kpis": k,
        "slides": slides,
    }
