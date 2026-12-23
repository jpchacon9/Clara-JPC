"""Rehearse the live change: move one cut of config.py and see who changes state and why.

The session asks for a change made live, with tests. Every cut of the review lives in
billpay/config.py; this module runs the review with the default config and with the
changed one, and returns the state transitions, the companies that moved (with the rule
that decided each side), how the other columns moved, and the tests that exercise the cut.
Nothing is written to disk: the default config is never touched.
"""
import os
import re
from collections import Counter
from dataclasses import fields
from datetime import date, datetime

from .config import DEFAULT, Config
from .review import review

EDITABLE = {
    "immature_from": ("datetime", "IMMATURE: activadas desde", "IMMATURE: activated from"),
    "active_from": ("datetime", "ACTIVE: pagos desde", "ACTIVE: payments from"),
    "active_to": ("datetime", "ACTIVE: pagos hasta", "ACTIVE: payments to"),
    "active_min_payments": ("int", "ACTIVE: pagos liquidados mínimos", "ACTIVE: minimum settled payments"),
    "coverage_from": ("date", "Cobertura completa desde", "Complete coverage from"),
    "coverage_to": ("date", "Cobertura completa hasta", "Complete coverage to"),
    "not_due_min_months": ("int", "NOT_DUE: meses mínimos con vencimientos", "NOT_DUE: minimum months with dues"),
    "contribution_months": ("months", "Meses de contribución", "Contribution months"),
}
COLUMNS = ("billpay_share_3m", "not_auto_matched_share_3m", "contribution_3m_mxn")
TESTS_DIR = os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))), "tests")


class WhatIfError(ValueError):
    pass


def parse(name: str, raw: str):
    if name not in EDITABLE:
        raise WhatIfError("unknown cut: %s" % name)
    kind = EDITABLE[name][0]
    raw = (raw or "").strip()[:80]
    try:
        if kind == "datetime":
            if len(raw) == 10:
                default = getattr(DEFAULT, name)
                raw += " %02d:%02d:%02d" % (default.hour, default.minute, default.second)
            return datetime.strptime(raw.replace("T", " "), "%Y-%m-%d %H:%M:%S")
        if kind == "date":
            return datetime.strptime(raw, "%Y-%m-%d").date()
        if kind == "int":
            v = int(raw)
            if not 0 <= v <= 12:
                raise WhatIfError("%s must be between 0 and 12" % name)
            return v
        months = tuple(m.strip() for m in raw.split(",") if m.strip())
        if not months or not all(re.fullmatch(r"\d{4}-\d{2}", m) for m in months):
            raise WhatIfError("months look like 2026-04,2026-05")
        return months
    except WhatIfError:
        raise
    except ValueError:
        raise WhatIfError("could not read %r for %s" % (raw, name))


def _fmt(v):
    if isinstance(v, (datetime, date)):
        return v.isoformat(sep=" ") if isinstance(v, datetime) else v.isoformat()
    if isinstance(v, tuple):
        return ",".join(v)
    return v


def tests_for(name: str) -> list:
    out = []
    if not os.path.isdir(TESTS_DIR):
        return out
    for fn in sorted(os.listdir(TESTS_DIR)):
        if not fn.startswith("test_") or not fn.endswith(".py"):
            continue
        current = None
        with open(os.path.join(TESTS_DIR, fn), encoding="utf-8") as fh:
            for line in fh:
                m = re.match(r"\s+def (test_\w+)", line)
                if m:
                    current = m.group(1)
                elif current and name in line:
                    out.append("%s::%s" % (fn[:-3], current))
                    current = None
    return out


def run(ds, changes: dict, sample: int = 40) -> dict:
    """changes: {cut: raw string}. Returns the comparison against the default config."""
    parsed = {k: parse(k, v) for k, v in changes.items() if v not in (None, "")}
    if not parsed:
        raise WhatIfError("change at least one cut")
    cfg = DEFAULT.with_changes(**parsed)
    before = {r.company_id: r for r in review(ds, DEFAULT)}
    after = {r.company_id: r for r in review(ds, cfg)}
    transitions = Counter()
    moved = []
    column_changes = Counter()
    for cid, a in before.items():
        b = after[cid]
        if a.retention_state != b.retention_state:
            transitions[(a.retention_state, b.retention_state)] += 1
            moved.append({"company_id": cid, "from": a.retention_state, "to": b.retention_state,
                          "why_before": (a.reasons or [""])[0], "why_after": (b.reasons or [""])[0]})
        for c in COLUMNS:
            if str(getattr(a, c)) != str(getattr(b, c)):
                column_changes[c] += 1
    states_before = Counter(r.retention_state for r in before.values())
    states_after = Counter(r.retention_state for r in after.values())
    moved.sort(key=lambda m: (m["from"], m["to"], m["company_id"]))
    tests = sorted({t for k in parsed for t in tests_for(k)})
    return {
        "changes": [{"cut": k, "default": _fmt(getattr(DEFAULT, k)), "new": _fmt(v)} for k, v in parsed.items()],
        "states_before": dict(states_before), "states_after": dict(states_after),
        "transitions": [{"from": f, "to": t, "n": n} for (f, t), n in transitions.most_common()],
        "n_moved": len(moved), "moved": moved[:sample],
        "column_changes": dict(column_changes),
        "tests": tests,
        "edit": ["billpay/config.py: %s = %r" % (k, v) for k, v in parsed.items()],
    }


def cuts(lang: str = "es") -> list:
    es = lang != "en"
    return [{"cut": k, "kind": kind, "label": les if es else len_, "default": _fmt(getattr(DEFAULT, k))}
            for k, (kind, les, len_) in EDITABLE.items()]
