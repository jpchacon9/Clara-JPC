"""A packet the app has never seen, built from the case packet: the session's "run it on other
companies" in one click.

From the eight CSVs it keeps a random subset of companies (all their rows in every file),
renames every id consistently (companies, payments, invoices, suppliers, batches,
allocations, sessions), shuffles row and column order, adds an unknown extra column, and
writes the files with a BOM and Windows line endings. Nothing about a company's own history
changes, so its five review columns must come out exactly as in the original packet. That is
the check: the app reads data, not ids, file order or formatting.
"""
import csv
import os
import random
from typing import Dict, List, Tuple

FILES = ("companies", "payments", "payment_allocations", "obligations", "monthly_economics",
         "data_coverage", "matching_sessions", "dashboard_snapshot")
ID_COLUMNS = {  # column -> prefix of the renamed id
    "company_id": "CMP", "payment_id": "PAY", "obligation_id": "OBL", "supplier_id": "SUP",
    "batch_id": "BAT", "allocation_id": "ALC", "session_id": "MSS",
}


def _read(folder: str, name: str) -> Tuple[List[str], List[Dict[str, str]]]:
    present = {f.lower(): f for f in os.listdir(folder)}
    path = os.path.join(folder, present[name + ".csv"])
    with open(path, newline="", encoding="utf-8-sig") as fh:
        reader = csv.DictReader(fh)
        return list(reader.fieldnames or []), list(reader)


def build(src_folder: str, out_folder: str, seed: int = 7, keep: float = 0.6) -> dict:
    rnd = random.Random(seed)
    header, companies = _read(src_folder, "companies")
    ids = sorted(r["company_id"] for r in companies)
    kept = set(rnd.sample(ids, max(1, int(round(len(ids) * keep)))))

    maps: Dict[str, Dict[str, str]] = {c: {} for c in ID_COLUMNS}
    counters = {c: rnd.randrange(50000, 80000) for c in ID_COLUMNS}

    def rename(col, value):
        if not value:
            return value
        m = maps[col]
        if value not in m:
            counters[col] += rnd.randrange(1, 4)
            m[value] = "%s-%06d" % (ID_COLUMNS[col], counters[col])
        return m[value]

    os.makedirs(out_folder, exist_ok=True)
    rows_out = {}
    kept_payments = set()
    for name in FILES:
        hdr, rows = _read(src_folder, name)
        if "company_id" in hdr:
            rows = [r for r in rows if r["company_id"] in kept]
        if name == "payments":
            kept_payments = {r["payment_id"] for r in rows}
        if name == "payment_allocations":   # no company column: follow the payment
            rows = [r for r in rows if r["payment_id"] in kept_payments]
        out = []
        for r in rows:
            r = dict(r)
            for col in ID_COLUMNS:
                if col in r:
                    r[col] = rename(col, r[col])
            r["note_internal"] = "synthetic"
            out.append(r)
        rnd.shuffle(out)
        cols = hdr[:]
        rnd.shuffle(cols)
        cols.insert(rnd.randrange(len(cols) + 1), "note_internal")
        path = os.path.join(out_folder, name.upper() + ".csv" if name == "payments" else name + ".csv")
        with open(path, "w", newline="", encoding="utf-8-sig") as fh:
            w = csv.DictWriter(fh, fieldnames=cols, lineterminator="\r\n")
            w.writeheader()
            w.writerows(out)
        rows_out[name] = len(out)
    return {"seed": seed, "companies": len(kept), "of": len(ids), "rows": rows_out,
            "company_map": dict(maps["company_id"])}


def check(original_ds, synthetic_ds, company_map: Dict[str, str]) -> dict:
    """Every kept company's five columns must equal the original's."""
    from .review import review
    orig = {r.company_id: r for r in review(original_ds)}
    synth = {r.company_id: r for r in review(synthetic_ds)}
    cols = ("retention_state", "billpay_share_3m", "not_auto_matched_share_3m", "contribution_3m_mxn")
    diffs = []
    for old, new in company_map.items():
        a, b = orig.get(old), synth.get(new)
        if a is None or b is None:
            diffs.append({"company_id": old, "new_id": new, "column": "row", "original": bool(a),
                          "synthetic": bool(b)})
            continue
        for c in cols:
            if str(getattr(a, c)) != str(getattr(b, c)):
                diffs.append({"company_id": old, "new_id": new, "column": c,
                              "original": str(getattr(a, c)), "synthetic": str(getattr(b, c))})
    states = {}
    for r in synth.values():
        states[r.retention_state] = states.get(r.retention_state, 0) + 1
    return {"companies_checked": len(company_map), "differences": diffs[:50],
            "n_differences": len(diffs), "identical": not diffs, "states": states}
