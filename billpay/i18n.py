"""Spanish (Mexico) for the English sentences the engine writes.

    from billpay.i18n import translate, localize
    translate("rule 5: lapsed; last settled payment never")
    -> "regla 5: perdida; último pago liquidado: nunca"
    localize(company_data(ds, "CMP-10088", ctx=ctx), "es")

The review, company story, at-risk worklist, match suggester, key findings and
retention curves build their text from a fixed set of templates (f-strings and
%-formats). RULES holds one regular expression per template, with groups for
the variable parts, and the Spanish to put in its place. Numbers, ids
(CMP-10088, OBL-..., PAY-...), amounts, dates, percentages and codes (LAPSED,
BULK_FILE, PROV_A, FIN0_120, ...) are copied as they are: digits are never
reformatted.

A string no rule covers comes back unchanged (never an exception);
untranslated() reports it. localize() only touches values under TEXT_KEYS.
Deterministic, standard library only.
"""
import copy
import re
from functools import lru_cache

# Keys whose values are human text in the JSON the web app serves (review rows,
# company_data, at_risk, suggest_for_company, key_findings, retention_curves,
# dataset summary, error bodies). Everything else (ids, codes, dates, numbers,
# dict keys) is never touched. "name" only carries text in retention series;
# "reason" also appears in coverage rows, where it holds codes that no rule
# matches, so they stay as they are.
TEXT_KEYS = frozenset({
    "story",             # company_data: what happened, one sentence per rule
    "reasons",           # review rows / company_data.review: rule-by-rule state
    "reason",            # suggestions: why an obligation set is proposed
    "suggested_action",  # at_risk rows
    "risk_flags",        # at_risk rows
    "title",             # key_findings
    "detail",            # key_findings
    "number",            # key_findings ("240 of 900", "MXN 4.75M/yr")
    "note",              # retention_curves
    "definitions",       # retention_curves (values only)
    "name",              # retention_curves series names
    "label",             # dataset summary / labelled tables
    "message",           # company_data for an unknown company
    "error",             # web error bodies
    "warnings",          # dataset summary: non-fatal load warnings
    "explanation",       # reserved for summary-like text
    "caveat",            # reserved for summary-like text
})

# ----------------------------------------------------------------- lookups

MONTH_ABBR = {"Jan": "ene", "Feb": "feb", "Mar": "mar", "Apr": "abr", "May": "may",
              "Jun": "jun", "Jul": "jul", "Aug": "ago", "Sep": "sep", "Oct": "oct",
              "Nov": "nov", "Dec": "dic"}
MONTH_FULL = {"January": "enero", "February": "febrero", "March": "marzo", "April": "abril",
              "May": "mayo", "June": "junio", "July": "julio", "August": "agosto",
              "September": "septiembre", "October": "octubre", "November": "noviembre",
              "December": "diciembre"}
_ABBR_TO_FULL = {a: MONTH_FULL[f] for f in MONTH_FULL for a in MONTH_ABBR if f.startswith(a)}

CHANNELS = {                      # company story: "Joined ... through <channel>"
    "Sales": "el equipo de Ventas",
    "self-serve": "autoservicio",
    "an accounting firm's referral": "la referencia de un despacho contable",
    "an unknown channel": "un canal desconocido",
}
USAGE_VERBS = {"fell": "cayó", "held": "se mantuvo", "grew": "creció"}
SOURCES = {                       # channel_source codes, lower-cased by the engine
    "erp sync": "sincronización con ERP",
    "erp_sync": "sincronización con ERP",
    "supplier receipt": "comprobante del proveedor",
    "supplier_receipt": "comprobante del proveedor",
    "marked paid by user": "marcada pagada por el usuario",
    "marked_paid_by_user": "marcada pagada por el usuario",
    "clara payment": "pago de Clara",
    "clara_payment": "pago de Clara",
    "no source": "sin fuente",
    "no_source": "sin fuente",
}
HOW_PAID = {
    "its ERP reports them paid": "su ERP las reporta pagadas",
    "supplier receipts show another paying account":
        "los comprobantes de los proveedores muestran otra cuenta pagadora",
    "the customer marks them paid by hand": "el cliente las marca como pagadas a mano",
}

# Fixed strings (no variable part), translated whole.
LITERALS = {
    # company story
    "No settled payment in the packet.": "Sin pagos liquidados en los datos.",
    "-> Obligations keep arriving but Clara cannot see how they were paid.":
        "-> Siguen llegando obligaciones, pero Clara no puede ver cómo se pagaron.",
    "Still active at the cut.": "Sigue activa al corte.",
    "Cannot be judged: Clara did not see all its obligations in Apr-Jun 2026.":
        "No se puede evaluar: Clara no vio todas sus obligaciones en abr-jun 2026.",
    "Not lost: it had obligations due in fewer than two of Apr-Jun 2026.":
        "No está perdida: tuvo obligaciones con vencimiento en menos de dos meses de abr-jun 2026.",
    "Lapsed: obligations were due in Apr-Jun 2026 and it made no settled payment since 1 May.":
        "Perdida: tuvo obligaciones con vencimiento en abr-jun 2026 y no liquidó ningún pago desde el 1 de mayo.",
    # at-risk actions
    "Move to the UUID bulk template (BULK_FILE_V2)":
        "Migrar a la plantilla de pago masivo con UUID (BULK_FILE_V2)",
    "Provider A bulk files: retry links on the next-day per-transfer detail":
        "Archivos masivos del proveedor A: reintentar el ligado con el detalle por "
        "transferencia del día siguiente",
    "Show how to pick the invoice when paying one by one (or pay from the invoices inbox)":
        "Mostrar cómo elegir la factura al pagar uno por uno (o pagar desde la bandeja de facturas)",
    "Walk the AP analyst through the matching screen before month-end":
        "Acompañar al analista de cuentas por pagar en la pantalla de conciliación antes del "
        "cierre de mes",
    # match suggester
    "exact amount": "monto exacto",
    "no due date": "sin fecha de vencimiento",
    "due the day of the payment": "vence el mismo día del pago",
    "only candidate": "único candidato",
    "no candidate: no open obligation of this company matches the amount "
    "(exactly, as a same-supplier sum or as a simple share)":
        "sin candidato: ninguna obligación abierta de esta compañía coincide con el monto "
        "(ni exacto, ni como suma de un mismo proveedor, ni como fracción simple)",
    # key findings: titles
    "The dashboard's 'half inactive' is mostly not lost":
        "La 'mitad inactiva' del tablero en su mayoría no está perdida",
    "The month-5 drop is the end of the FIN0_120 offer":
        "La caída del mes 5 es el fin de la oferta FIN0_120",
    "The dashboard's 'half inactive' overstates churn":
        "La 'mitad inactiva' del tablero exagera la pérdida",
    "Mid-size companies that pay one by one leave":
        "Las compañías medianas que pagan uno por uno se van",
    "Unlinked payments come from bulk files without UUID, worst on Provider A":
        "Los pagos sin ligar vienen de archivos masivos sin UUID, sobre todo con el proveedor A",
    "Rising unlinked share precedes late lapses":
        "Una proporción creciente de pagos sin ligar anticipa los abandonos tardíos",
    "Price is not what drove the mid-size losses":
        "El precio no explica las pérdidas de compañías medianas",
    "What lapses cost": "Lo que cuestan los abandonos",
    "The retention investment beats the collections pilot on the same measure":
        "La inversión en retención supera al piloto de cobranza con la misma métrica",
    "No option pays back its engineering inside 12 months; A + F builds the most":
        "Ninguna opción recupera su costo de ingeniería en 12 meses; A + F es la que más valor genera",
    # retention curves
    "Dashboard: all cohorts, paid in 30-day period":
        "Tablero: todas las cohortes, con pago en el periodo de 30 días",
    "Dashed: the dashboard. Solid: offer and non-offer companies separated, retained = "
    "a settled payment in the last 60 days. The month-5 drop is the FIN0_120 offer "
    "ending at day 120; non-offer companies do not drop at month 5.":
        "Línea punteada: el tablero. Línea continua: compañías con y sin oferta por separado; "
        "retenida = un pago liquidado en los últimos 60 días. La caída del mes 5 es el fin de "
        "la oferta FIN0_120 en el día 120; las compañías sin oferta no caen en el mes 5.",
    "dashboard_snapshot.csv as is: share of the activation-month cohort with "
    "a settled payment in 30-day period p (period 1 = days 0-29). The "
    "'dashboard_average_30d' series pools every cohort that has completed "
    "period p, so each period averages a different set of cohorts.":
        "dashboard_snapshot.csv tal cual: proporción de la cohorte del mes de activación con un "
        "pago liquidado en el periodo de 30 días p (periodo 1 = días 0-29). La serie "
        "'dashboard_average_30d' agrupa todas las cohortes que ya completaron el periodo p, así "
        "que cada periodo promedia un conjunto distinto de cohortes.",
    "Keys are '<activation month> offer' and '<activation month> no offer' "
    "(FIN0_120 companies split from the rest of their cohort). A company counts "
    "as retained in period p if it has a settled payment in period p or p-1 "
    "(a 60-day window), so bimonthly payers (RCV/INFONAVIT on odd months, "
    "suppliers every two months) are not counted as lost every other period. "
    "Periods are shown only when every company in the group has completed them.":
        "Las llaves son '<mes de activación> offer' y '<mes de activación> no offer' "
        "(las compañías FIN0_120 separadas del resto de su cohorte). Una compañía cuenta como "
        "retenida en el periodo p si tiene un pago liquidado en el periodo p o p-1 (ventana de "
        "60 días), para que quienes pagan cada dos meses (RCV/INFONAVIT en meses impares, "
        "proveedores bimestrales) no cuenten como perdidas un periodo sí y otro no. Un periodo "
        "solo se muestra cuando todas las compañías del grupo ya lo completaron.",
    "Same definitions pooled across cohorts by group: offer, no_offer, "
    "no_offer_small (team <= 2), no_offer_mid (team >= 3), "
    "sep_dec_2025_accountant (activated Sep-Dec 2025 but not eligible for the "
    "offer). '_30d' = dashboard definition, '_60d' = 60-day window, "
    "'_paid_or_not_due' = paid in period p OR no obligation due in period p. "
    "A pooled period is shown when at least 20 companies have completed it.":
        "Mismas definiciones, agrupando cohortes por grupo: offer, no_offer, no_offer_small "
        "(equipo <= 2), no_offer_mid (equipo >= 3), sep_dec_2025_accountant (activadas en "
        "sep-dic 2025 pero sin derecho a la oferta). '_30d' = definición del tablero, '_60d' = "
        "ventana de 60 días, '_paid_or_not_due' = pagó en el periodo p O no tenía obligaciones "
        "con vencimiento en el periodo p. Un periodo agrupado se muestra cuando al menos 20 "
        "compañías ya lo completaron.",
    # web errors
    "not found": "no encontrado",
    "authentication required": "se requiere autenticación",
    "bad Content-Length": "Content-Length inválido",
    "send the ZIP as the request body": "envía el ZIP como cuerpo de la solicitud",
    "dataset not found (uploads are kept in memory only)":
        "conjunto de datos no encontrado (las cargas solo se guardan en memoria)",
    "the upload is not a valid ZIP file": "la carga no es un archivo ZIP válido",
    "the ZIP expands beyond the limit": "el ZIP descomprimido excede el límite",
}


# ----------------------------------------------------------------- helpers

def _one(n) -> bool:
    try:
        return abs(float(str(n).replace(",", ""))) == 1
    except ValueError:
        return False


def _pl(n, singular, plural):
    return singular if _one(n) else plural


_MON = "|".join(sorted(list(MONTH_FULL) + list(MONTH_ABBR), key=len, reverse=True))


def _full(name):
    return MONTH_FULL.get(name) or _ABBR_TO_FULL.get(name, name)


def months_es(s: str) -> str:
    """'8 Jan 2026' -> '8 de enero de 2026', 'Apr-Jun 2026' -> 'abr-jun 2026', ..."""
    s = re.sub(r"\b(\d{1,2}) (%s) (\d{4})\b" % _MON,
               lambda m: "%s de %s de %s" % (m.group(1), _full(m.group(2)), m.group(3)), s)
    s = re.sub(r"\b(\d{1,2}) (%s)\b" % _MON,
               lambda m: "%s de %s" % (m.group(1), _full(m.group(2))), s)
    s = re.sub(r"\b(%s)-(%s)\b" % ("|".join(MONTH_ABBR), "|".join(MONTH_ABBR)),
               lambda m: "%s-%s" % (MONTH_ABBR[m.group(1)], MONTH_ABBR[m.group(2)]), s)
    s = re.sub(r"\b(%s) (\d{4})\b" % _MON,
               lambda m: "%s de %s" % (_full(m.group(1)), m.group(2)), s)
    return s


def _sources(text: str) -> str:
    """'erp sync 73, supplier receipt 1' -> 'sincronización con ERP 73, ...'."""
    out = []
    for item in text.split(", "):
        m = re.fullmatch(r"(.+?) (\d+)", item)
        if m and m.group(1) in SOURCES:
            out.append("%s %s" % (SOURCES[m.group(1)], m.group(2)))
        else:
            out.append(item)
    return ", ".join(out)


def _coverage_gaps(text: str) -> str:
    """'DISCONNECTED 2026-04-24 to 2026-07-05 AUTH_EXPIRED, ...' (review rule 3)."""
    def one(m):
        tail = " (%s)" % m.group(4) if m.group(4) else ""
        return "%s del %s al %s%s" % (m.group(1), m.group(2), m.group(3), tail)
    return re.sub(r"(\S+) (\S+) to (\S+)(?: ([A-Z][A-Z0-9_]*))?(?=, |$)", one, text)


# ----------------------------------------------------------------- rules

def _rule_2_met(m):
    n = m.group(1)
    return "regla 2: %s %s del %s al %s; el último, el %s" % (
        n, _pl(n, "pago liquidado creado", "pagos liquidados creados"),
        m.group(2), m.group(3), m.group(4))


def _rule_2_short(m):
    n = m.group(1)
    return "regla 2 no se cumple: solo %s %s del %s al %s; se necesitan %s" % (
        n, _pl(n, "pago liquidado creado", "pagos liquidados creados"),
        m.group(2), m.group(3), m.group(4))


def _rule_3(m):
    n = m.group(1)
    out = "regla 3: %s %s del %s al %s fuera de un periodo COMPLETE (primer día: %s)" % (
        n, _pl(n, "día", "días"), m.group(2), m.group(3), m.group(4))
    if m.group(5):
        out += "; " + _coverage_gaps(m.group(5))
    return out


def _rule_4(m):
    n, hit = m.group(1), m.group(3)
    return "regla 4: solo %s de los meses %s %s obligaciones con vencimiento (%s)" % (
        n, m.group(2), _pl(n, "tiene", "tienen"), "ninguno" if hit == "none" else hit)


def _rule_5(m):
    last = m.group(1)
    return "regla 5: perdida; último pago liquidado: %s" % ("nunca" if last == "never" else last)


def _joined(m):
    when = "(sin fecha de activación)" if m.group(1) == "(no activation date)" else "el %s" % m.group(1)
    out = "Se dio de alta %s a través de %s" % (when, CHANNELS.get(m.group(2), m.group(2)))
    if m.group(3):
        out += " con la oferta de entrada %s (%s%% de financiamiento por %s días, terminó %s)" % (
            m.group(3), m.group(4), m.group(5),
            "en fecha desconocida" if m.group(6) == "?" else "el %s" % m.group(6))
    return out + "."


def _usage(m):
    return ("El uso %s al terminar la oferta el %s: %s pagos liquidados al mes durante la oferta "
            "(%s%% con crédito), %s al mes después." % (
                USAGE_VERBS[m.group(1)], m.group(2), m.group(3), m.group(4), m.group(5)))


def _peak(m):
    n = m.group(2)
    return ("Mes pico: %s, con %s %s; %s al mes en sus primeros %s meses, %s al mes en %s." % (
        m.group(1), n, _pl(n, "pago liquidado", "pagos liquidados"), m.group(3), m.group(4),
        m.group(5), months_es(m.group(6))))


def _bursts(m):
    n = m.group(1)
    return ("Paga por rachas: %s %s sin pagos entre meses activos (uso estacional o por "
            "proyecto)." % (n, _pl(n, "mes", "meses")))


def _last_paid(m):
    n = m.group(2)
    return "Último pago liquidado el %s (%s %s antes del corte), %s vía %s." % (
        m.group(1), n, _pl(n, "día", "días"), m.group(3), m.group(4))


def _scheduled(m):
    out = ("Usa BillPay sobre todo para aportaciones programadas de RCV/INFONAVIT (%s de %s "
           "pagos SCHEDULED)" % (m.group(1), m.group(2)))
    if m.group(3):
        out += ("; el %s%% de las facturas de proveedores que pagó se fue por fuera de BillPay "
                "(OUTSIDE)" % m.group(3))
    return out + "."


def _since(m):
    src = " (%s)" % _sources(m.group(4)) if m.group(4) else ""
    return ("Desde entonces vencieron %s obligaciones (MXN %s): %s%% del monto se pagó por fuera "
            "(OUTSIDE)%s, %s%% por un canal desconocido (UNKNOWN), %s%% sin pago conocido y %s%% "
            "con BillPay." % (m.group(1), m.group(2), m.group(3), src, m.group(5), m.group(6),
                              m.group(7)))


def _other_channel(m):
    how = " (%s)" % HOW_PAID.get(m.group(1), m.group(1)) if m.group(1) else ""
    return ("-> Siguen llegando obligaciones y se pagan por otro canal%s: volvió a su banco, ERP "
            "o contador en lugar de dejar de pagar." % how)


def _coverage(m):
    why = m.group(5)
    why = "sin motivo indicado" if why == "no reason given" else why
    return ("La visibilidad de Clara sobre sus obligaciones estuvo en %s del %s al %s (%s %s): "
            "podrían faltar obligaciones de ese periodo." % (
                m.group(1), m.group(2), m.group(3), m.group(4), why))


def _friction(m):
    out = ("Fricción al ligar: %s de %s pagos en abr-jun 2026 no se ligaron automáticamente (%s%%"
           % (m.group(1), m.group(2), m.group(3)))
    if m.group(4):
        out += ", vs %s%% en ene-mar" % m.group(4)
    return out + ")."


def _before_stop(m):
    n = m.group(3)
    span = "su último mes activo" if _one(n) else "sus últimos %s meses activos" % n
    if _one(n):
        span = "su último %s mes activo" % n
    return ("Antes de dejar de usarlo: %s de %s pagos en %s no se ligaron automáticamente (la "
            "fricción al ligar pudo haberla alejado)." % (m.group(1), m.group(2), span))


def _spent(m):
    n = m.group(2)
    return ("Dedicó %s minutos en la pantalla de conciliación para ligar %s %s a mano (%s min por "
            "pago)." % (m.group(1), n, _pl(n, "pago", "pagos"), m.group(3)))


def _still_unlinked(m):
    n = m.group(1)
    return ("%s %s sin ligar; el sugeridor tiene una coincidencia de confianza HIGH para %s de "
            "%s." % (n, _pl(n, "pago liquidado sigue", "pagos liquidados siguen"), m.group(2),
                     _pl(n, "él", "ellos")))


def _state(m):
    rest = m.group(2)
    return "Estado %s.%s" % (m.group(1), (" " + translate(rest)) if rest else "")


def _review_links(m):
    n = m.group(1)
    return "Revisar con el cliente %s %s (~%s min de ligado manual)" % (
        n, _pl(n, "liga sugerida", "ligas sugeridas"), m.group(2))


def _days(n, after):
    return "%s %s %s del pago" % (n, _pl(n, "día", "días"), "después" if after else "antes")


def _prefixed(spanish):
    """Settlement notes may come as 'OBL-...: note' when a suggestion has several invoices."""
    def fn(m):
        return ("%s: %s" % (m.group(1), spanish(m))) if m.group(1) else spanish(m)
    return fn


_OBL = r"(?:([A-Z]{2,}-\d+): )?"
_N = r"(-?[\d,.]+)"          # a number as printed
_X = r"(.+?)"                # any value (findings print numbers, MXN amounts, or None)

_RAW_RULES = [
    # ---- review.py: retention_state reasons
    (r"rule 1: activated (.+), on or after (.+)", "regla 1: activada el {1}, a partir del {2}"),
    (r"rule 2 not met: no settled payment created (\S+) to (\S+)",
     "regla 2 no se cumple: ningún pago liquidado creado del {1} al {2}"),
    (r"rule 2 not met: only (\d+) settled payment\(s\) created (\S+) to (\S+), (\d+) needed",
     _rule_2_short),
    (r"rule 2: (\d+) settled payment\(s\) created (\S+) to (\S+), last on (.+)", _rule_2_met),
    (r"rule 3 not met: coverage COMPLETE every day (\S+) to (\S+)",
     "regla 3 no se cumple: cobertura COMPLETE todos los días del {1} al {2}"),
    (r"rule 3: (\d+) day\(s\) of (\S+) to (\S+) not inside a COMPLETE period \(first (\S+)\)"
     r"(?:; (.*))?", _rule_3),
    (r"rule 4 not met: obligations due in (.+)",
     "regla 4 no se cumple: hay obligaciones con vencimiento en {1}"),
    (r"rule 4: only (\d+) of (\S+) have an obligation due \((.*)\)", _rule_4),
    (r"rule 5: lapsed; last settled payment (.+)", _rule_5),

    # ---- company.py: story
    (r"Lapsed only under the (\d+)-payment rule: (\d+) settled payment since 1 May \(last on (\S+?)"
     r"(, bimonthly RCV/INFONAVIT)?\), so it has not stopped paying; under Annex 1 it would be "
     r"ACTIVE\.",
     lambda m: "Perdida solo por la regla de %s pagos: %s pago liquidado desde el 1 de mayo (el "
               "último, el %s%s), así que no ha dejado de pagar; con el Anexo 1 sería ACTIVE." % (
                   m.group(1), m.group(2), m.group(3),
                   ", RCV/INFONAVIT bimestral" if m.group(4) else "")),
    (r"Joined (\S+|\(no activation date\)) through (.+?)"
     r"(?: with the entry offer (\S+) \((\d+)% financing for (\d+) days, ended (\S+)\))?\.", _joined),
    (r"Usage (fell|held|grew) after the offer ended on (\S+): %s settled payments a month during "
     r"the offer \(%s%% on credit\), %s a month after\." % (_N, _N, _N), _usage),
    (r"Peak month (\S+) with (\d+) settled payments?; %s a month in its first (\d+) months, "
     r"%s a month in (.+?)\." % (_N, _N), _peak),
    (r"Pays in bursts: (\d+) month\(s\) without payments between active months "
     r"\(seasonal or project-based use\)\.", _bursts),
    (r"Last settled payment (\S+) \((\d+) days? before the cut\), (\S+) via (\S+)\.", _last_paid),
    (r"Uses BillPay mainly for scheduled RCV/INFONAVIT contributions \((\d+) of (\d+) payments "
     r"SCHEDULED\)(?:; (\d+)% of the supplier invoices it paid went OUTSIDE BillPay)?\.", _scheduled),
    (r"Since then (\d+) obligations \(MXN ([\d,.]+)\) came due: (\S+)% of the amount paid "
     r"OUTSIDE(?: \((.+?)\))?, (\S+)% channel UNKNOWN, (\S+)% not known paid, (\S+)% with "
     r"BillPay\.", _since),
    (r"-> Obligations keep arriving and are paid through another channel(?: \((.+?)\))?: it went "
     r"back to its bank, ERP or accountant rather than stopping paying\.", _other_channel),
    (r"Few obligations came due after the last payment \((\d+)\): it may simply have had nothing "
     r"to pay\.",
     "Vencieron pocas obligaciones después del último pago ({1}): quizá simplemente no tenía "
     "nada que pagar."),
    (r"Clara's view of its obligations was (\S+) from (\S+) to (\S+) \((\S+) (.+?)\): obligations "
     r"in that period may be missing\.", _coverage),
    (r"Linking friction: (\d+) of (\d+) payments in Apr-Jun 2026 were not linked automatically "
     r"\((\d+)%(?:, vs (\d+)% in Jan-Mar)?\)\.", _friction),
    (r"Before it stopped: (\d+) of (\d+) payments in its last (\d+) active months were not linked "
     r"automatically \(linking friction may have pushed it away\)\.", _before_stop),
    (r"Spent (\d+) minutes in the matching screen to link (\d+) payments? by hand "
     r"\(%s min per payment\)\." % _N, _spent),
    (r"Bulk files are getting bigger: %s payments per file in Q1 2026, %s in Q2\." % (_N, _N),
     "Los archivos masivos son cada vez más grandes: {1} pagos por archivo en Q1 2026, {2} en Q2."),
    (r"(\d+) settled payment\(s\) are still unlinked; the suggester has a HIGH-confidence match "
     r"for (\d+) of them\.", _still_unlinked),
    (r"State ([A-Z_]+)\.(?: (.*))?", _state),
    (r"Too new to judge \(activated on or after (.+)\)\.",
     lambda m: "Demasiado nueva para evaluarla (activada a partir del %s)." % months_es(m.group(1))),
    (r"Company (\S+|\(empty\)) not found: it is not in companies\.csv \((\d+) companies "
     r"loaded\)\. Ids look like (\S+)\.",
     lambda m: "Compañía %s no encontrada: no está en companies.csv (%s compañías cargadas). "
               "Los ids tienen la forma %s." % (
                   "(vacío)" if m.group(1) == "(empty)" else m.group(1), m.group(2), m.group(3))),

    # ---- atrisk.py: risk_flags (joined with "; ") and suggested_action
    (r"high: (\d+)% of (\d+) payments in (\d+) days not auto-linked",
     "alto: {1}% de {2} pagos en {3} días sin ligado automático"),
    (r"rising: ([+-]?\d+) points Q2 vs Q1", "al alza: {1} puntos Q2 vs Q1"),
    (r"bulk files growing: %s -> %s payments per file" % (_N, _N),
     "archivos masivos creciendo: {1} -> {2} pagos por archivo"),
    (r"call before the (\w+) month-end close",
     lambda m: "llamar antes del cierre de mes de %s" % _full(m.group(1))),
    (r"Review (\d+) suggested links? with the customer \(~(\d+) min of hand linking\)",
     _review_links),

    # ---- matching.py: suggestion reasons (parts joined with ", ")
    (r"pays the remaining balance of (\S+) after earlier payment\(s\)",
     "paga el saldo restante de {1} tras pago(s) anterior(es)"),
    (r"(\d+) invoices of (\S+) add up to the payment exactly",
     "{1} facturas de {2} suman exactamente el pago"),
    (r"partial payment: (\S+) of invoice (\S+) \((MXN [\d,.]+)\)",
     "pago parcial: {1} de la factura {2} ({3})"),
    (r"due (\d+) days? after payment", lambda m: "vence " + _days(m.group(1), True)),
    (r"due (\d+) days? before payment", lambda m: "venció " + _days(m.group(1), False)),
    (r"due (-?\d+) to (-?\d+) days from payment", "vencen entre {1} y {2} días respecto al pago"),
    (r"1 of (\d+) candidates", "1 de {1} candidatos"),
    (_OBL + r"already marked paid outside BillPay \((.+?)\) on (\S+)",
     _prefixed(lambda m: "ya marcada como pagada por fuera de BillPay (%s) el %s" % (
         SOURCES.get(m.group(2), m.group(2)), m.group(3)))),
    (_OBL + r"supplier receipt shows it was paid from BillPay",
     _prefixed(lambda m: "el comprobante del proveedor muestra que se pagó desde BillPay")),
    (_OBL + r"settled within (\d+) days of the payment",
     _prefixed(lambda m: "liquidada dentro de los %s días del pago" % m.group(2))),

    # ---- analysis.py: key findings, one sentence at a time
    (r"%s of %s companies older than six months had no payment in the last 30 days, but %s paid "
     r"since 1 May \(%s of them only bimonthly RCV/INFONAVIT\), %s had nothing due and %s lost "
     r"their SAT/ERP connection\." % ((_X,) * 6),
     "{1} de {2} compañías con más de seis meses no tuvieron pagos en los últimos 30 días, pero "
     "{3} pagaron desde el 1 de mayo ({4} de ellas solo RCV/INFONAVIT bimestral), {5} no tenían "
     "nada por vencer y {6} perdieron su conexión con el SAT o el ERP."),
    (r"Really lapsed: %s \(%s\)\." % (_X, _X), "Perdidas de verdad: {1} ({2})."),
    (r"Offer companies lapse ([\d.]+)x more and lost money while free",
     "Las compañías con oferta abandonan {1}x más y perdieron dinero mientras fue gratis"),
    (r"%s of %s companies older than six months had no payment in the last 30 days: %s are "
     r"ACTIVE \(%s or more payments since 1 May\), %s had nothing due, %s lost their SAT/ERP "
     r"connection and %s are LAPSED\." % ((_X,) * 7),
     "{1} de {2} compañías con más de seis meses no tuvieron pagos en los últimos 30 días: {3} "
     "están ACTIVE ({4} o más pagos desde el 1 de mayo), {5} no tenían nada por vencer, {6} "
     "perdieron su conexión con el SAT o el ERP y {7} están LAPSED."),
    (r"%s LAPSED in all \(%s\), %s of them paid once in the last 30 days\." % ((_X,) * 3),
     "{1} LAPSED en total ({2}); {3} de ellas pagaron una vez en los últimos 30 días."),
    (r"%s LAPSED in all \(%s\)\." % ((_X,) * 2), "{1} LAPSED en total ({2})."),
    (r"%s of them paid since 1 May, fewer than %s times \(%s on the bimonthly RCV/INFONAVIT "
     r"schedule\); without them, %s left \(%s\)\." % ((_X,) * 5),
     "{1} de ellas pagaron desde el 1 de mayo, menos de {2} veces ({3} con el calendario "
     "bimestral de RCV/INFONAVIT); sin ellas, se fueron {4} ({5})."),
    (r"Offer companies fall from %s%% paying in period 4 to %s%% in period 5 \(offer ends day "
     r"120\)\." % (_X, _X),
     "Las compañías con oferta caen de {1}% con pagos en el periodo 4 a {2}% en el periodo 5 "
     "(la oferta termina el día 120)."),
    (r"Non-offer companies: %s%% -> %s%%\." % (_X, _X), "Compañías sin oferta: {1}% -> {2}%."),
    (r"The non-offer odd/even sawtooth \(%s points\) is bimonthly payers and disappears with a "
     r"60-day window\." % _X,
     "El serrucho par/impar de las compañías sin oferta ({1} puntos) se debe a quienes pagan "
     "cada dos meses y desaparece con una ventana de 60 días."),
    (r"%s of the %s LAPSED came with the offer; one-person finance teams in the offer lapse "
     r"%s\." % (_X, _X, _X),
     "{1} de las {2} LAPSED llegaron con la oferta; con equipos de finanzas de una sola persona, "
     "las de la oferta abandonan en un {3}."),
    (r"Contribution %s during the offer months, %s after\." % (_X, _X),
     "Contribución de {1} durante los meses de oferta y de {2} después."),
    (r"Finance's figures reproduce: %s free payments, %s financed\." % (_X, _X),
     "Las cifras de Finanzas se reproducen: {1} pagos gratuitos, {2} financiados."),
    (r"Mid companies \(finance team >= 3\) lapse %s vs %s for small\." % (_X, _X),
     "Las compañías medianas (equipo de finanzas >= 3) abandonan {1} vs {2} de las pequeñas."),
    (r"Those whose first 30 days are mostly SINGLE payments lapse %s; those on bulk files %s\."
     % (_X, _X),
     "Las que en sus primeros 30 días pagan sobre todo con SINGLE abandonan {1}; las que usan "
     "archivos masivos, {2}."),
    (r"%s of %s mid companies activated this year are single-led today\." % (_X, _X),
     "{1} de {2} compañías medianas activadas este año hoy pagan principalmente uno por uno."),
    (r"Bulk files via Provider A end unlinked %s of the time \(Provider B %s, inbox %s, new bulk "
     r"template %s\)\." % ((_X,) * 4),
     "Los archivos masivos vía el proveedor A quedan sin ligar el {1} de las veces (proveedor B "
     "{2}, bandeja de facturas {3}, nueva plantilla masiva {4})."),
    (r"The matcher links %s of unreferenced Provider A payments vs %s on B\." % (_X, _X),
     "El conciliador automático liga el {1} de los pagos sin referencia del proveedor A vs {2} "
     "en el B."),
    (r"Each manual link costs ~%s minutes, %s of sessions fall at month-end\." % (_X, _X),
     "Cada ligado manual cuesta ~{1} minutos y el {2} de las sesiones cae en el cierre de mes."),
    (r"Mid companies past day 150 whose unlinked share rose lapse %s vs %s\." % (_X, _X),
     "Las compañías medianas con más de 150 días cuya proporción de pagos sin ligar subió "
     "abandonan {1} vs {2}."),
    (r"%s active mid companies show it now \(%s a year of contribution\)\." % (_X, _X),
     "{1} compañías medianas activas lo muestran hoy ({2} al año de contribución)."),
    (r"Only %s LAPSED mid company last paid in (\w+ \d{4}) or later; %s left in (\d{4}), before "
     r"Fintech A\." % (_X, _X),
     lambda m: "Solo %s %s LAPSED pagó por última vez en %s o después; %s se fueron en %s, antes "
               "de Fintech A." % (m.group(1), _pl(m.group(1), "compañía mediana",
                                                  "compañías medianas"),
                                  months_es(m.group(2)), m.group(3), m.group(4))),
    (r"SPEI fees earned %s against %s of financing fees: the business is credit\." % (_X, _X),
     "Las comisiones SPEI generaron {1} frente a {2} de comisiones de financiamiento: el negocio "
     "es el crédito."),
    (r"Pre-lapse run rate of LAPSED companies: mid %s, small %s, offer %s a year \(offer %s at "
     r"list price\)\." % ((_X,) * 4),
     "Ritmo anual previo al abandono de las compañías LAPSED: medianas {1}, pequeñas {2}, con "
     "oferta {3} al año (con oferta {4} a precio de lista)."),
    (r"Mid companies are %s of the last 12 months' contribution\." % _X,
     "Las compañías medianas aportan el {1} de la contribución de los últimos 12 meses."),
    (r"12-month incremental contribution minus cost \(eng-weeks x 28k \+ external\), base case: "
     r"A %s, C %s \(low %s vs %s, high %s vs %s\)\." % ((_X,) * 6),
     "Contribución incremental a 12 meses menos costo (semanas de ingeniería x 28k + externos), "
     "caso base: A {1}, C {2} (bajo {3} vs {4}, alto {5} vs {6})."),
    (r"C's month-12 run rate is %s/yr in the base case because collections replace credit-line "
     r"financing \(1\.5%% margin\) with a 0\.3%% fee; A's is %s/yr\." % (_X, _X),
     "El ritmo anual de C en el mes 12 es de {1}/año en el caso base porque la cobranza sustituye "
     "el financiamiento con línea de crédito (margen de 1.5%) por una comisión de 0.3%; el de A "
     "es de {2}/año."),
    (r"On the strict 12-month measure every option is negative \(A \+ F %s, D %s, C %s\) because "
     r"retention value arrives after month 6\." % ((_X,) * 3),
     "Con la métrica estricta de 12 meses todas las opciones son negativas (A + F {1}, D {2}, "
     "C {3}) porque el valor de la retención llega después del mes 6."),
    (r"Over 24 months only A \(alone or with F\) turns positive \(A \+ F %s; D %s, C %s\)\."
     % ((_X,) * 3),
     "A 24 meses solo A (sola o con F) se vuelve positiva (A + F {1}; D {2}, C {3})."),
    (r"A \+ F uses %s of (\d+) eng-weeks\." % _X,
     "A + F usa {1} de {2} semanas de ingeniería."),
    # key findings: "number" cells
    (r"(\S+) of (\S+)", "{1} de {2}"),
    (r"(.+)/yr", "{1}/año"),

    # ---- analysis.py: retention series names
    (r"FIN0_120 offer cohorts, paid in last (\d+) days",
     "Cohortes con oferta FIN0_120, con pago en los últimos {1} días"),
    (r"No offer, finance team (<=|>=) (\d+), paid in last (\d+) days",
     "Sin oferta, equipo de finanzas {1} {2}, con pago en los últimos {3} días"),

    # ---- io.py warnings, load errors and web errors
    (r"(\S+): (\d+) value\(s\) in (\S+) could not be parsed and were left empty",
     "{1}: {2} valor(es) en {3} no se pudieron leer y se dejaron vacíos"),
    (r"companies\.csv: (\d+) duplicated company_id \(first row kept\)",
     "companies.csv: {1} company_id duplicado(s) (se conservó la primera fila)"),
    (r"(\S+): (\d+) row\(s\) for companies not in companies\.csv \(ignored\)",
     "{1}: {2} fila(s) de compañías que no están en companies.csv (ignoradas)"),
    (r"payment_allocations\.csv: (\d+) row\(s\) point to unknown payments",
     "payment_allocations.csv: {1} fila(s) apuntan a pagos desconocidos"),
    (r"(\S+): unexpected (\S+) value\(s\) (.+)", "{1}: valor(es) inesperado(s) en {2}: {3}"),
    (r"companies\.csv: (\d+) company\(ies\) without activated_at",
     "companies.csv: {1} compañía(s) sin activated_at"),
    (r"data folder not found: (.+)", "no se encontró la carpeta de datos: {1}"),
    (r"missing file\(s\) in (.+?): (.+)", "falta(n) archivo(s) en {1}: {2}"),
    (r"(\S+) is empty: it has no header row", "{1} está vacío: no tiene fila de encabezados"),
    (r"(\S+) is missing column\(s\): (.+)", "a {1} le falta(n) columna(s): {2}"),
    (r"the ZIP has too many entries \((\d+)\)", "el ZIP tiene demasiados archivos ({1})"),
    (r"the ZIP contains (.+) more than once", "el ZIP contiene {1} más de una vez"),
    (r"the ZIP expands beyond (\d+) MB", "el ZIP descomprimido excede {1} MB"),
    (r"the ZIP is larger than (\d+) MB", "el ZIP pesa más de {1} MB"),
    (r"company (\S+) is not in this dataset", "la compañía {1} no está en este conjunto de datos"),
    (r"internal error: (\S+)", "error interno: {1}"),
    (r"could not process the upload: (\S+)", "no se pudo procesar la carga: {1}"),
]

RULES = [(re.compile(re.escape(en)), es) for en, es in LITERALS.items()]
RULES += [(re.compile(p), r) for p, r in _RAW_RULES]


def _apply(rule, m):
    rep = rule
    if callable(rep):
        return rep(m)
    return rep.format(m.group(0), *[g if g is not None else "" for g in m.groups()])


def _unit(s: str):
    """Spanish for `s` if one rule covers all of it, else None."""
    for rx, rep in RULES:
        m = rx.fullmatch(s)
        if m:
            return _apply(rep, m)
    return None


_SENTENCE = re.compile(r"(?<=[.!?])(\s+)(?=[A-Z0-9(\-'])")
_SEPARATORS = (_SENTENCE, re.compile(r"(; )"), re.compile(r"(, )"))


def _tr(s: str, level: int = 0) -> str:
    # Split complete sentences before trying broad variable templates. A
    # template with a non-greedy capture and a final period can otherwise
    # swallow later sentences when matched against the entire paragraph.
    sentences = _SENTENCE.split(s)
    if len(sentences) > 1:
        return "".join(p if k % 2 else _tr(p, 0) for k, p in enumerate(sentences))
    out = _unit(s)
    if out is not None:
        return out
    for i in range(max(level, 1), len(_SEPARATORS)):
        parts = _SEPARATORS[i].split(s)
        if len(parts) > 1:
            # parts alternate text, separator, text, ...
            # Restart at the most specific separator for each chunk. Keeping
            # `i + 1` here skipped sentence boundaries after a semicolon, so
            # later complete sentences could remain in English.
            return "".join(p if k % 2 else _tr(p, 0) for k, p in enumerate(parts))
    return s


@lru_cache(maxsize=8192)
def _translate_es(text: str) -> str:
    core = text.strip()
    if not core:
        return text
    lead = text[:len(text) - len(text.lstrip())]
    trail = text[len(text.rstrip()):]
    return lead + _tr(core) + trail


def translate(text: str, lang: str = "es") -> str:
    """Spanish for one generated English string (lang "es"); anything else: unchanged."""
    if lang != "es" or not isinstance(text, str):
        return text
    try:
        return _translate_es(text)
    except Exception:  # never break a page over a sentence
        return text


# ----------------------------------------------------------------- untranslated

# English words that never appear in the Spanish output (function words and the
# domain words of the generated sentences). Words shared with Spanish ("a",
# "no", "vs", "min") are left out on purpose.
_EN_MARKERS = frozenset("""
the of and to in with was were is are be been has have had from after before by for on an
it its that this these those which who what when where while not only but or at as than then
since into over under per via still also each every their them they there here more most
payment payments paid pay pays settled linked unlinked link links linking invoice invoices
company companies month months day days rule met due lapsed lapse lapses offer supplier
suppliers provider customer review state joined through usage peak last first few bulk file
files spent minutes screen hand candidate candidates amount exact partial remaining balance
share rising high growing found missing empty error not found yr year
""".split())

_STRIP = [
    re.compile(r"(?<![^\W\d_])'[^']+'"),           # quoted literals ('dashboard_average_30d')
    re.compile(r"\S+\.(?:csv|zip|json)\b", re.I),  # file names
    re.compile(r"\S*_\S*"),                        # snake_case / CODE_NAMES
    re.compile(r"[A-Z]{2,}-\d+"),                  # ids
]


def untranslated(text) -> bool:
    """True when `text` still reads as English prose (codes, ids and numbers do not count)."""
    if not isinstance(text, str):
        return False
    s = text
    for rx in _STRIP:
        s = rx.sub(" ", s)
    for word in re.findall(r"[^\W\d_]+", s):
        if len(word) > 1 and word.isupper():
            continue  # a code: LAPSED, OUTSIDE, SAT, MXN
        if word.lower() in _EN_MARKERS:
            return True
    return False


# ----------------------------------------------------------------- localize

def _text_value(value, lang):
    if isinstance(value, str):
        return translate(value, lang)
    if isinstance(value, dict):
        return {k: _text_value(v, lang) for k, v in value.items()}
    if isinstance(value, (list, tuple)):
        return type(value)(_text_value(v, lang) for v in value)
    return copy.deepcopy(value)


def _walk(obj, lang):
    if isinstance(obj, dict):
        return {k: (_text_value(v, lang) if k in TEXT_KEYS else _walk(v, lang))
                for k, v in obj.items()}
    if isinstance(obj, (list, tuple)):
        return type(obj)(_walk(v, lang) for v in obj)
    return copy.deepcopy(obj)


def localize(obj, lang: str = "es"):
    """Deep copy of JSON-like `obj` with the values under TEXT_KEYS translated.

    Keys, ids, codes, dates and numbers are never changed; `obj` is not mutated.
    """
    if lang != "es":
        return copy.deepcopy(obj)
    return _walk(obj, lang)
