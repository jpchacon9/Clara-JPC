"""Every date and threshold that the review depends on lives here.

Annex 1 of the case defines the windows. Changing a cut (for example in a live
session) means changing one value here; the tests in tests/test_config_change.py
show the effect of moving a window.
"""
from dataclasses import dataclass, field, replace
from datetime import date, datetime
from typing import Tuple


@dataclass(frozen=True)
class Config:
    # "Now" is Monday 6 July 2026 09:00 (Mexico City). Data runs to the end of 5 July.
    now: datetime = datetime(2026, 7, 6, 9, 0, 0)
    data_end: datetime = datetime(2026, 7, 5, 23, 59, 59)

    # Rule 1, IMMATURE: activated_at on or after this instant.
    immature_from: datetime = datetime(2026, 1, 8, 0, 0, 0)

    # Rule 2, ACTIVE: at least `active_min_payments` SETTLED payments created inside
    # [active_from, active_to]. Annex 1 asks for one; the live change raised it to two.
    active_from: datetime = datetime(2026, 5, 1, 0, 0, 0)
    active_to: datetime = datetime(2026, 7, 5, 23, 59, 59)
    active_min_payments: int = 2

    # Rule 3, INSUFFICIENT_DATA: every day in [coverage_from, coverage_to] must sit
    # inside a COMPLETE period of data_coverage.csv.
    coverage_from: date = date(2026, 4, 1)
    coverage_to: date = date(2026, 6, 30)

    # Rule 4, NOT_DUE: fewer than `not_due_min_months` of these months have an
    # obligation with due_at in the month.
    due_months: Tuple[str, ...] = ("2026-04", "2026-05", "2026-06")
    not_due_min_months: int = 2

    # billpay_share_3m: obligations with due_at in [share_from, share_to].
    share_from: date = date(2026, 4, 1)
    share_to: date = date(2026, 6, 30)

    # not_auto_matched_share_3m: SETTLED payments created in [match_from, match_to].
    match_from: datetime = datetime(2026, 4, 1, 0, 0, 0)
    match_to: datetime = datetime(2026, 6, 30, 23, 59, 59)

    # contribution_3m_mxn: these calendar months of monthly_economics.csv.
    contribution_months: Tuple[str, ...] = ("2026-04", "2026-05", "2026-06")

    def with_changes(self, **kwargs) -> "Config":
        return replace(self, **kwargs)


DEFAULT = Config()
