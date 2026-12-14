"""Portfolio story behind the dashboard's misleading 30-day inactive count."""
from collections import Counter
from datetime import timedelta

from .analysis import DATA_END, _ctx


def portfolio_story(ds):
    ctx = _ctx(ds)
    mature = list(ctx.matured)
    inactive = [cid for cid in mature if not any(
        p["created_at"] >= DATA_END - timedelta(days=30) for p in ctx.settled[cid])]
    buckets = Counter(ctx.state(cid) for cid in inactive)
    active_scheduled = [cid for cid in inactive if ctx.state(cid) == "ACTIVE" and ctx.settled[cid]
                       and all(p["origin"] == "SCHEDULED" for p in ctx.settled[cid])]
    lapsed = sum(ctx.state(cid) == "LAPSED" for cid in mature)
    return {
        "cut": DATA_END.isoformat(sep=" "),
        "matured": len(mature),
        "inactive_30d": len(inactive),
        "still_active": buckets.get("ACTIVE", 0),
        "active_scheduled_only": len(active_scheduled),
        "not_due": buckets.get("NOT_DUE", 0),
        "insufficient_data": buckets.get("INSUFFICIENT_DATA", 0),
        "truly_lapsed": buckets.get("LAPSED", 0),
        "lapsed_rate": round(lapsed / len(mature), 4) if mature else None,
        "states": {state: sum(ctx.state(cid) == state for cid in ctx.ids)
                   for state in ("ACTIVE", "LAPSED", "NOT_DUE", "INSUFFICIENT_DATA", "IMMATURE")},
    }
