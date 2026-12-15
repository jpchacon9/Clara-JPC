"""Payment incident desk: answer "what happened, to whom, how much, what now" without AI.

Give it one thing: a payment (PAY-…), a bulk file (BAT-…), a supplier (SUP-…), a company
(CMP-…) or a provider and a day ("PROV_A 2026-06-15"). It returns the facts from the eight
files: the timeline, the blast radius (companies, payments, MXN, how many rejected or never
linked), and a fixed checklist written from those facts. Every line is computed; nothing is
generated.
"""
import re
from collections import Counter, defaultdict
from datetime import datetime, timedelta

from .analysis import _ctx

LINK_ES = {"AUTO_CREATE": "ligado al crearse (traía UUID)", "AUTO_MATCHER": "ligado por el conciliador",
           "MANUAL": "ligado a mano", "NEVER": "nunca se ligó"}
LINK_EN = {"AUTO_CREATE": "linked at creation (had the UUID)", "AUTO_MATCHER": "linked by the matcher",
           "MANUAL": "linked by hand", "NEVER": "never linked"}


class _Index:
    def __init__(self, ctx):
        self.ctx = ctx
        self.pay = {}
        self.by_batch = defaultdict(list)
        self.by_provider_day = defaultdict(list)
        for cid in ctx.ids:
            for p in ctx.ix.payments.get(cid, []):
                self.pay[p["payment_id"]] = p
                if p["batch_id"]:
                    self.by_batch[p["batch_id"]].append(p)
                if p["created_at"]:
                    self.by_provider_day[(p["provider"], p["created_at"].date().isoformat())].append(p)
        self.obl = {o["obligation_id"]: o for o in ctx.ds.obligations}
        self.by_supplier = defaultdict(list)
        for o in ctx.ds.obligations:
            self.by_supplier[o["supplier_id"]].append(o)
        self.alloc_by_obl = defaultdict(list)
        for a in ctx.ds.payment_allocations:
            self.alloc_by_obl[a["obligation_id"]].append(a)
        self.sessions = defaultdict(list)
        for s in ctx.ds.matching_sessions:
            self.sessions[s["company_id"]].append(s)


def _index(ds):
    ctx = _ctx(ds)
    ix = getattr(ctx, "_incident_ix", None)
    if ix is None:
        ix = ctx._incident_ix = _Index(ctx)
    return ix


def _link(ix, p):
    if p["status"] != "SETTLED":
        return "REJECTED"
    return ix.ctx.link.get(p["payment_id"], "NEVER")


def _row(ix, p):
    return {"payment_id": p["payment_id"], "company_id": p["company_id"],
            "created_at": p["created_at"].isoformat(sep=" ") if p["created_at"] else "",
            "origin": p["origin"], "provider": p["provider"], "funding": p["funding"],
            "batch_id": p["batch_id"], "amount_mxn": float(p["amount_mxn"] or 0),
            "status": p["status"], "link": _link(ix, p)}


def _blast(ix, payments):
    links = Counter(_link(ix, p) for p in payments)
    companies = Counter(p["company_id"] for p in payments)
    amount = sum(float(p["amount_mxn"] or 0) for p in payments)
    at_risk = [p for p in payments if _link(ix, p) in ("NEVER", "REJECTED")]
    states = Counter(ix.ctx.state(c) for c in companies)
    return {"payments": len(payments), "companies": len(companies), "amount_mxn": round(amount, 2),
            "rejected": links.get("REJECTED", 0), "never_linked": links.get("NEVER", 0),
            "linked_by_hand": links.get("MANUAL", 0),
            "linked_automatically": links.get("AUTO_CREATE", 0) + links.get("AUTO_MATCHER", 0),
            "amount_at_risk_mxn": round(sum(float(p["amount_mxn"] or 0) for p in at_risk), 2),
            "company_states": dict(states),
            "top_companies": [{"company_id": c, "payments": n, "state": ix.ctx.state(c)}
                              for c, n in companies.most_common(10)]}


def _checklist(ix, payments, blast, lang):
    es = lang != "en"
    out = []
    prov = Counter(p["provider"] for p in payments)
    bulk_a = sum(p["provider"] == "PROV_A" and p["origin"] == "BULK_FILE" for p in payments)
    if blast["rejected"]:
        out.append(("%d pago(s) rechazados (MXN %s): confirmar con el proveedor el motivo y si el "
                    "dinero regresó a la cuenta; avisar a cada compañía antes de reintentar."
                    if es else "%d rejected payment(s) (MXN %s): confirm the reason with the provider "
                    "and whether the money returned; tell each company before retrying.")
                   % (blast["rejected"], "{:,.0f}".format(sum(float(p["amount_mxn"] or 0)
                                                               for p in payments if p["status"] != "SETTLED"))))
    if blast["never_linked"]:
        msg = ("%d pago(s) liquidados nunca se ligaron a su factura: el proveedor pagó, pero la "
               "compañía no lo ve conciliado." if es else
               "%d settled payment(s) never linked to an invoice: the supplier was paid, but the "
               "company does not see it reconciled.") % blast["never_linked"]
        if bulk_a:
            msg += (" Son de archivos masivos de Proveedor A: el detalle llega al día siguiente; "
                    "reintentar el ligado con ese archivo antes de pedir trabajo manual."
                    if es else " They come from Provider A bulk files: the detail arrives the next "
                    "day; retry linking with that file before asking for manual work.")
        out.append(msg)
    if blast["linked_by_hand"]:
        out.append(("%d pago(s) se ligaron a mano: ~%d minutos de trabajo del cliente (50 min por pago)."
                    if es else "%d payment(s) were linked by hand: ~%d minutes of customer work "
                    "(50 min per payment).") % (blast["linked_by_hand"], blast["linked_by_hand"] * 50))
    if blast["companies"]:
        out.append(("Avisar primero a las compañías con más pagos afectados (lista abajo); %d de ellas "
                    "están ACTIVE." if es else "Contact the companies with the most affected payments "
                    "first (list below); %d of them are ACTIVE.")
                   % blast["company_states"].get("ACTIVE", 0))
    out.append("Proveedores: %s." % ", ".join("%s %d" % kv for kv in prov.most_common())
               if es else "Providers: %s." % ", ".join("%s %d" % kv for kv in prov.most_common()))
    out.append("Registrar el incidente con: qué pasó, desde cuándo, a cuántos, cuánto dinero y "
               "qué falta por confirmar." if es else "Log the incident with: what happened, since when, "
               "to how many, how much money and what is still unconfirmed.")
    return out


PROVIDER_DAY = re.compile(r"^(PROV_[A-Z])\s+(\d{4}-\d{2}-\d{2})$", re.I)


def lookup(ds, query: str, lang: str = "es") -> dict:
    ix = _index(ds)
    q = (query or "").strip()
    es = lang != "en"
    link_names = LINK_ES if es else LINK_EN
    m = PROVIDER_DAY.match(q)
    up = q.upper()
    if m:
        prov, day = m.group(1).upper(), m.group(2)
        payments = ix.by_provider_day.get((prov, day), [])
        kind, title = "provider_day", ("%s el %s" if es else "%s on %s") % (prov, day)
        timeline = []
        if payments:
            first = min(p["created_at"] for p in payments)
            last = max(p["created_at"] for p in payments)
            timeline = [{"at": first.isoformat(sep=" "), "what": "primer pago del día" if es else "first payment of the day"},
                        {"at": last.isoformat(sep=" "), "what": "último pago del día" if es else "last payment of the day"}]
    elif up.startswith("PAY-"):
        p = ix.pay.get(up)
        payments = [p] if p else []
        kind, title = "payment", up
        timeline = []
        if p:
            timeline.append({"at": p["created_at"].isoformat(sep=" ") if p["created_at"] else "",
                             "what": ("creado (%s, %s, MXN %s)" if es else "created (%s, %s, MXN %s)")
                             % (p["origin"], p["provider"], "{:,.2f}".format(float(p["amount_mxn"] or 0)))})
            for a in ix.ctx.alloc.get(p["payment_id"], []):
                o = ix.obl.get(a["obligation_id"]) or {}
                timeline.append({"at": a["allocated_at"].isoformat(sep=" ") if a["allocated_at"] else "",
                                 "what": ("ligado %s a %s (proveedor %s, vence %s)" if es else
                                          "linked %s to %s (supplier %s, due %s)")
                                 % (a["method"], a["obligation_id"], o.get("supplier_id", "?"), o.get("due_at", "?"))})
            timeline.append({"at": "", "what": ("estado: %s · %s" if es else "status: %s · %s")
                             % (p["status"], link_names.get(_link(ix, p), _link(ix, p)))})
            if p["created_at"]:
                near = [s for s in ix.sessions.get(p["company_id"], [])
                        if p["created_at"] <= s["started_at"] <= p["created_at"] + timedelta(days=40)]
                for s in sorted(near, key=lambda s: s["started_at"])[:3]:
                    timeline.append({"at": s["started_at"].isoformat(sep=" "),
                                     "what": ("sesión de ligado manual: %d min, %d pagos" if es else
                                              "manual linking session: %d min, %d payments")
                                     % (s["minutes"], s["payments_linked"])})
    elif up.startswith("BAT-"):
        payments = ix.by_batch.get(up, [])
        kind, title = "batch", up
        timeline = [{"at": min(p["created_at"] for p in payments).isoformat(sep=" "),
                     "what": ("archivo masivo con %d pagos" if es else "bulk file with %d payments") % len(payments)}] if payments else []
    elif up.startswith("SUP-") or up in ix.by_supplier:
        obls = ix.by_supplier.get(up, [])
        pids = {a["payment_id"] for o in obls for a in ix.alloc_by_obl.get(o["obligation_id"], [])}
        payments = [ix.pay[x] for x in pids if x in ix.pay]
        kind, title = "supplier", up
        unpaid = [o for o in obls if not o["settled_at"]]
        timeline = [{"at": "", "what": ("%d facturas de este proveedor, %d sin pagar" if es else
                                        "%d invoices from this supplier, %d unpaid") % (len(obls), len(unpaid))}]
    elif up.startswith("CMP-"):
        cid = up.split()[0]
        payments = [p for p in ix.ctx.ix.payments.get(cid, [])
                    if p["created_at"] and p["created_at"] >= datetime(2026, 4, 1)]
        kind, title = "company", ("%s desde abril 2026" if es else "%s since April 2026") % cid
        timeline = []
    else:
        return {"ok": False, "error": ("Escribe un PAY-, BAT-, SUP-, CMP- o un proveedor y día, por "
                                       "ejemplo «PROV_A 2026-06-15»." if es else
                                       "Type a PAY-, BAT-, SUP-, CMP- or a provider and day, for "
                                       "example “PROV_A 2026-06-15”.")}
    if not payments and kind != "supplier":
        return {"ok": False, "error": ("No encontré pagos para «%s»." if es else "No payments found for “%s”.") % q}
    payments = sorted(payments, key=lambda p: p["created_at"] or datetime.min)
    blast = _blast(ix, payments)
    return {"ok": True, "kind": kind, "title": title, "timeline": timeline, "blast": blast,
            "checklist": _checklist(ix, payments, blast, lang),
            "payments": [_row(ix, p) for p in payments[:200]],
            "truncated": max(0, len(payments) - 200)}


def examples(ds) -> list:
    """Ready-made queries for rehearsal: the busiest Provider A day, a bulk file with
    unlinked payments, a rejected payment, a supplier with many companies."""
    ix = _index(ds)
    out = []
    a_days = [(k, v) for k, v in ix.by_provider_day.items() if k[0] == "PROV_A"]
    if a_days:
        (prov, day), _ = max(a_days, key=lambda kv: sum(_link(ix, p) == "NEVER" for p in kv[1]))
        out.append("%s %s" % (prov, day))
    bats = [(b, ps) for b, ps in ix.by_batch.items() if any(_link(ix, p) == "NEVER" for p in ps)]
    if bats:
        out.append(max(bats, key=lambda kv: (sum(_link(ix, p) == "NEVER" for p in kv[1]), kv[0]))[0])
    rej = sorted(p["payment_id"] for p in ix.pay.values() if p["status"] == "REJECTED")
    if rej:
        out.append(rej[-1])
    sups = sorted(ix.by_supplier.items(), key=lambda kv: (-len({o["company_id"] for o in kv[1]}), kv[0]))
    if sups:
        out.append(sups[0][0])
    return out
