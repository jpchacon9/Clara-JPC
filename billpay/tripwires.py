"""The bet's traffic light: the memo's "what changes course", computed from the data.

Each signal has a monthly series (complete months only), the value it is judged on, a
threshold, a status and what the status triggers. Status is one of:
  ok        the bet holds on this signal
  watch     close to the threshold, or the sample is too small to judge
  tripped   the threshold is crossed: do what `triggers` says
  baseline  the problem A must fix, measured before A ships (no verdict yet)
  pending   measured after launch (the date says when)
"""
from collections import Counter, defaultdict
from datetime import date, timedelta

from .analysis import _ctx

MONTHS = ("2026-01", "2026-02", "2026-03", "2026-04", "2026-05", "2026-06")
Q3_START = date(2026, 7, 1)
F_READOUT = Q3_START + timedelta(weeks=10)
NOT_AUTO = ("MANUAL", "NEVER")


def _share(a, b):
    return round(a / b, 4) if b else None


def build(ds) -> dict:
    ctx = _ctx(ds)
    cached = getattr(ctx, "_tripwires", None)
    if cached is not None:
        return cached
    m = defaultdict(Counter)
    for c in ctx.ids:
        for p in ctx.settled[c]:
            k = p["created_at"].strftime("%Y-%m")
            if k not in MONTHS:
                continue
            link = ctx.link[p["payment_id"]]
            m[k]["all"] += 1
            m[k]["own"] += p["funding"] == "OWN_FUNDS"
            if p["provider"] == "PROV_A" and p["origin"] == "BULK_FILE":
                m[k]["abulk"] += 1
                m[k]["abulk_na"] += link in NOT_AUTO
            if p["origin"] == "BULK_FILE_V2":
                m[k]["v2"] += 1
                m[k]["v2_na"] += link in NOT_AUTO
    minutes = Counter()
    for s in ds.matching_sessions:
        k = s["started_at"].strftime("%Y-%m")
        if k in MONTHS:
            minutes[k] += int(s["minutes"] or 0)
    new_mid = defaultdict(Counter)
    for c in ctx.ids:
        a = ctx.act(c)
        k = a.strftime("%Y-%m")
        if k not in MONTHS[:-1] or ctx.seg(c) != "mid":   # June has not reached day 30
            continue
        new_mid[k]["n"] += 1
        new_mid[k]["single"] += Ctx_workflow(ctx, c) == "single-led"

    signals = []

    # 1. Payments on the UUID bulk template stay above 5% unlinked -> A's template does not work.
    v2 = sum(m[k]["v2"] for k in MONTHS)
    v2_na = sum(m[k]["v2_na"] for k in MONTHS)
    v2_share = _share(v2_na, v2)
    status = "tripped" if (v2_share or 0) > 0.05 else ("watch" if v2 < 200 else "ok")
    signals.append({
        "id": "uuid_template_unlinked", "unit": "share",
        "es": "Pagos con plantilla UUID que no se ligan solos", "en": "UUID-template payments not linked automatically",
        "value": v2_share, "n": v2, "threshold": 0.05, "direction": "above_is_bad", "status": status,
        "series": [{"month": k, "value": _share(m[k]["v2_na"], m[k]["v2"]), "n": m[k]["v2"]} for k in MONTHS],
        "note_es": "%d de %d pagos (solo junio). La muestra es chica: se juzga cuando haya 200." % (v2_na, v2),
        "note_en": "%d of %d payments (June only). Small sample: judge it at 200." % (v2_na, v2),
        "triggers_es": "Si pasa de 5%: la plantilla no basta; revisar el formato con Proveedor A antes de la etapa 2.",
        "triggers_en": "Above 5%: the template is not enough; review the format with Provider A before stage 2.",
    })

    # 2. Own-funds payers leaving for free SPEI (Fintech A went free in April 2026).
    before = [k for k in MONTHS if k <= "2026-03"]
    after = ["2026-05", "2026-06"]
    sh_b = _share(sum(m[k]["own"] for k in before), sum(m[k]["all"] for k in before))
    sh_a = _share(sum(m[k]["own"] for k in after), sum(m[k]["all"] for k in after))
    drop = round((sh_b or 0) - (sh_a or 0), 4)
    status = "tripped" if drop > 0.05 else ("watch" if drop > 0.025 else "ok")
    signals.append({
        "id": "own_funds_share", "unit": "share",
        "es": "Pagos con fondos propios (los que el SPEI gratis podría llevarse)",
        "en": "Payments with own funds (the ones free SPEI could take)",
        "value": sh_a, "baseline": sh_b, "threshold": round((sh_b or 0) - 0.05, 4),
        "direction": "below_is_bad", "status": status,
        "series": [{"month": k, "value": _share(m[k]["own"], m[k]["all"]), "n": m[k]["all"]} for k in MONTHS],
        "note_es": "Ene–mar %.1f%%, may–jun %.1f%%: no cayó tras abril." % (100 * (sh_b or 0), 100 * (sh_a or 0)),
        "note_en": "Jan–Mar %.1f%%, May–Jun %.1f%%: no drop after April." % (100 * (sh_b or 0), 100 * (sh_a or 0)),
        "triggers_es": "Si cae más de 5 puntos: probar precio solo en pagos con fondos propios.",
        "triggers_en": "If it falls more than 5 points: test price on own-funds payments only.",
    })

    # 3. F's first readout.
    signals.append({
        "id": "f_readout", "unit": "date",
        "es": "Lectura del experimento F (semana 10)", "en": "Experiment F readout (week 10)",
        "value": F_READOUT.isoformat(), "status": "pending",
        "series": [],
        "note_es": "Base: medianas que pagan uno por uno al día 30 se van 91%. Sin mejora a la semana 10, la etapa 2 se detiene.",
        "note_en": "Baseline: mid companies paying one by one at day 30 lapse 91%. No gain by week 10 stops stage 2.",
        "triggers_es": "Sin mejora: la etapa 2 de A se detiene y sus 12 semanas van a B (ERP).",
        "triggers_en": "No gain: A's stage 2 stops and its 12 weeks go to B (ERP).",
    })

    # 4. What A must lower: Provider A bulk payments not linked automatically.
    last = MONTHS[-1]
    a_share = _share(m[last]["abulk_na"], m[last]["abulk"])
    signals.append({
        "id": "prov_a_bulk_unlinked", "unit": "share",
        "es": "Pagos masivos en Proveedor A que no se ligan solos (lo que A debe bajar)",
        "en": "Provider A bulk payments not linked automatically (what A must lower)",
        "value": a_share, "threshold": 0.05, "direction": "above_is_bad", "status": "baseline",
        "series": [{"month": k, "value": _share(m[k]["abulk_na"], m[k]["abulk"]), "n": m[k]["abulk"]} for k in MONTHS],
        "note_es": "Junio: %d de %d. Meta de la etapa 1: menos de 5%%." % (m[last]["abulk_na"], m[last]["abulk"]),
        "note_en": "June: %d of %d. Stage 1 target: below 5%%." % (m[last]["abulk_na"], m[last]["abulk"]),
        "triggers_es": "Si no baja tras el reintento: el archivo de detalle no llega a tiempo; escalar con Proveedor A.",
        "triggers_en": "If it does not fall after the retry: the detail file is late; escalate with Provider A.",
    })

    # 5. Customer hours spent linking by hand.
    signals.append({
        "id": "manual_minutes", "unit": "minutes",
        "es": "Minutos de clientes ligando pagos a mano", "en": "Customer minutes spent linking payments by hand",
        "value": minutes[last], "status": "baseline", "direction": "above_is_bad",
        "series": [{"month": k, "value": minutes[k]} for k in MONTHS],
        "note_es": "Junio: %d horas de trabajo de clientes, sobre todo al cierre." % round(minutes[last] / 60),
        "note_en": "June: %d hours of customer work, mostly at close." % round(minutes[last] / 60),
        "triggers_es": "Debe caer al menos a la mitad en el trimestre siguiente a la etapa 1.",
        "triggers_en": "Must at least halve in the quarter after stage 1.",
    })

    # 6. F's pool: new mid companies paying one by one at day 30.
    pool = [k for k in MONTHS if new_mid[k]["n"]]
    signals.append({
        "id": "mid_single_led_new", "unit": "per_month",
        "es": "Medianas nuevas que pagan uno por uno al día 30 (quienes entran a F)",
        "en": "New mid companies paying one by one at day 30 (who enters F)",
        "value": round(sum(new_mid[k]["single"] for k in pool) / max(1, len(pool)), 1),
        "threshold": 10, "direction": "below_is_bad",
        "status": "watch" if sum(new_mid[k]["single"] for k in pool) / max(1, len(pool)) < 10 else "ok",
        "series": [{"month": k, "value": new_mid[k]["single"], "n": new_mid[k]["n"]} for k in pool],
        "note_es": "Promedio por mes de alta, ene–may 2026: %.1f de %.1f medianas nuevas. Con tan pocas, "
                   "F se lee mejor inscribiendo a todas las medianas nuevas." % (
                       sum(new_mid[k]["single"] for k in pool) / max(1, len(pool)),
                       sum(new_mid[k]["n"] for k in pool) / max(1, len(pool))),
        "note_en": "Average per signup month, Jan–May 2026: %.1f of %.1f new mid companies. With so few, "
                   "F reads better enrolling every new mid company." % (
                       sum(new_mid[k]["single"] for k in pool) / max(1, len(pool)),
                       sum(new_mid[k]["n"] for k in pool) / max(1, len(pool))),
        "triggers_es": "Si llegan menos de 10 al mes, F tarda más en leerse: avisar el nuevo plazo.",
        "triggers_en": "Under 10 a month, F takes longer to read: announce the new date.",
    })

    counts = Counter(s["status"] for s in signals)
    out = {"signals": signals, "counts": dict(counts), "months": list(MONTHS),
           "readout": F_READOUT.isoformat()}
    ctx._tripwires = out
    return out


def Ctx_workflow(ctx, c):
    return ctx.workflow(ctx.first(c, 30))
