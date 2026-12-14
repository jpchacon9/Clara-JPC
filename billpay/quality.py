"""Compact, explainable data-quality report for the review web app."""
from collections import Counter

from .io import FILES


def report(ds):
    companies = {c["company_id"] for c in ds.companies}
    coverage = ds.data_coverage
    status_counts = Counter(r["status"] for r in coverage)
    source_counts = {}
    for source in sorted({r["source"] for r in coverage}):
        rows = [r for r in coverage if r["source"] == source]
        source_counts[source] = {
            "complete": sum(r["status"] == "COMPLETE" for r in rows),
            "partial": sum(r["status"] == "PARTIAL" for r in rows),
            "disconnected": sum(r["status"] == "DISCONNECTED" for r in rows),
            "companies": len({r["company_id"] for r in rows}),
            "period_from": min((r["period_start"].isoformat() for r in rows
                                 if r["period_start"]), default=""),
            "period_to": max((r["period_end"].isoformat() for r in rows
                               if r["period_end"]), default=""),
        }
    covered = {r["company_id"] for r in coverage}
    critical = {
        "companies.activated_at": (ds.companies, "activated_at"),
        "obligations.due_at": (ds.obligations, "due_at"),
        "obligations.amount_mxn": (ds.obligations, "amount_mxn"),
        "payments.created_at": (ds.payments, "created_at"),
        "data_coverage.period_start": (coverage, "period_start"),
        "data_coverage.period_end": (coverage, "period_end"),
    }
    empty_fields = {key: sum(row.get(column) in (None, "") for row in rows)
                    for key, (rows, column) in critical.items()}
    empty_fields = {key: count for key, count in empty_fields.items() if count}
    return {
        "tables": [{"name": name, "rows": len(ds.tables[name])} for name in FILES],
        "coverage": {
            "rows": len(coverage), "companies": len(covered),
            "without_records": len(companies - covered),
            "complete": status_counts.get("COMPLETE", 0),
            "partial": status_counts.get("PARTIAL", 0),
            "disconnected": status_counts.get("DISCONNECTED", 0),
            "by_source": source_counts,
        },
        "warnings": list(ds.warnings),
        "warning_count": len(ds.warnings),
        "empty_critical_fields": empty_fields,
        "company_count": len(companies),
        "unknown_statuses": sorted(status_counts.keys() - {"COMPLETE", "PARTIAL", "DISCONNECTED"}),
    }
