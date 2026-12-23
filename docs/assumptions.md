# Assumptions for company_review.csv

Every interpretation decision behind the five columns of Annex 1. Each one is
pinned by a test (file::Class::test). Two independent implementations
(`billpay/review.py` and `tests/reference_review.py`) agree on all of them. On
`data/` they give identical strings for all 1,200 rows and all five columns
(`tests/test_reference_match.py`).

Run: `python3 -m unittest discover -s tests -v` (Python 3.9+, standard library only).

## General

| # | Decision | Test |
|---|----------|------|
| G1 | All timestamps are naive Mexico City local time. There is no timezone conversion. A `T` between date and time is accepted. | test_robustness::TestUnseenFolderVariants::test_everything_at_once_through_cli |
| G2 | Windows are closed intervals with one-second precision. Date-only columns (`due_at`, `period_start`, `period_end`) are compared as dates. | test_rules (all `*_edge*`, `*_exactly_*`, `*_one_second_*` tests) |
| G3 | "As it is at the cut": every row in the packet is used as is, including July 2026 settlements and links. Nothing is rebuilt as of an earlier date. | test_rules::TestNotAutoMatchedShare::test_july_auto_link_still_counts, test_rules::TestBillpayShare::test_settled_in_july_counts_by_due_date |
| G4 | A "settled payment" is a `payments.csv` row with `status = SETTLED`. REJECTED payments never count. `obligations.settled_at` plays no part in rules 1 to 5. | test_rules::TestActive::test_rejected_payment_in_window_does_not_count |
| G5 | Codes are compared after trimming whitespace and upper-casing (`settled`, `auto`, `complete`). | test_robustness::TestUnseenFolderVariants::test_lower_case_codes |
| G6 | There is one output row per distinct `company_id` in companies.csv. On a duplicate, the first row wins. Rows in other files for unknown companies are ignored (with a warning). | test_rules::TestCompanyScope::*, test_invariants::*::test_one_row_per_company |
| G7 | Rounding is ROUND_HALF_UP to 3 decimals (shares) and 2 decimals (amounts), with a decimal point and no thousands separator. Annex 1 accepts ±1 in the last decimal, so ties may go either way. | test_rules::TestRoundingTolerance, test_rules::TestContribution::test_two_decimals_no_thousands_separator |
| G8 | Zero is never printed as `-0.00`. | test_rules::TestContribution::test_never_negative_zero, test_tiny_negative_rounds_to_plain_zero |
| G9 | The shares and the contribution are computed for every company, whatever its retention_state (IMMATURE included). | test_rules::TestBillpayShare::test_share_computed_for_every_state |

## retention_state

| # | Decision | Test |
|---|----------|------|
| R1 | IMMATURE means `activated_at >= 2026-01-08 00:00:00`. 2026-01-07 23:59:59 is mature. | test_rules::TestImmature::* |
| R2 | ACTIVE means at least **two** distinct SETTLED payments (by `payment_id`) with `2026-05-01 00:00:00 <= created_at <= 2026-07-05 23:59:59`, by `created_at` (not by settlement date). Annex 1 asked for one; the live change raised it to two (`Config.active_min_payments`). Two payments the same day count as two; the same `payment_id` twice counts once. A payment after the data end does not count. | test_rules::TestActive::*, test_config_change::test_back_to_annex_1_one_payment |
| R3 | Coverage is the UNION of COMPLETE periods across all sources (SAT_SYNC, ERP_SYNC). Both ends are included. PARTIAL and DISCONNECTED periods cover nothing, and they do not cancel a COMPLETE period of another source for the same days. No coverage rows means INSUFFICIENT_DATA. | test_rules::TestInsufficientData::* |
| R4 | NOT_DUE counts obligations of any `obligation_type` (supplier invoices and GOV_RCV_INFONAVIT) and any settlement status (paid, unknown channel or unpaid). Only `due_at` decides the month. | test_rules::TestNotDue::* |
| R5 | Rules are applied in order, and the first match wins. For example, an IMMATURE company with recent payments is IMMATURE, and an ACTIVE company with a coverage gap is ACTIVE. | test_rules::TestImmature::test_immature_wins_over_active, test_rules::TestActive::test_active_wins_over_insufficient_data |

## billpay_share_3m

| # | Decision | Test |
|---|----------|------|
| B1 | The base is obligations with `2026-04-01 <= due_at <= 2026-06-30` and `settled_channel` in {BILLPAY, OUTSIDE}. UNKNOWN and empty channels are excluded. The share is weighted by `amount_mxn`. | test_rules::TestBillpayShare::test_unknown_and_empty_channels_excluded, test_by_amount_not_count |
| B2 | The window is decided by `due_at`, not by `settled_at`. A June obligation settled in July counts. | test_rules::TestBillpayShare::test_settled_in_july_counts_by_due_date |
| B3 | The column is empty when there is no base. It is also empty when the base's total amount is 0 (division undefined); that case does not occur in `data/`. An all-OUTSIDE base gives `0.000`, not empty. | test_rules::TestBillpayShare::test_empty_*, test_all_outside_is_zero_not_empty |

## not_auto_matched_share_3m

| # | Decision | Test |
|---|----------|------|
| N1 | The base is SETTLED payments with `2026-04-01 00:00:00 <= created_at <= 2026-06-30 23:59:59`, counted by payment, not by amount. | test_rules::TestNotAutoMatchedShare::test_window_edges_and_rejected_excluded |
| N2 | A payment with at least one AUTO allocation is auto-matched, even if it also has MANUAL rows. | test_rules::TestNotAutoMatchedShare::test_both_auto_and_manual_counts_as_auto |
| N3 | A payment with no allocation row ("never linked") is not auto-matched. | test_rules::TestNotAutoMatchedShare::test_no_allocation_counts_as_not_auto |
| N4 | The allocation date does not matter: an AUTO link made in July counts (G3). | test_rules::TestNotAutoMatchedShare::test_july_auto_link_still_counts |
| N5 | The column is empty when there is no settled payment in the window, even if there are rejected ones. | test_rules::TestNotAutoMatchedShare::test_empty_when_only_rejected |

## contribution_3m_mxn

| # | Decision | Test |
|---|----------|------|
| C1 | This is the sum of `monthly_economics.contribution_mxn` for months 2026-04, 2026-05 and 2026-06 only. The column is taken as given; it is not recomputed from its parts. | test_rules::TestContribution::test_sums_only_april_to_june |
| C2 | A company with no rows for those months gets `0.00`. | test_rules::TestContribution::test_zero_with_no_rows |

## The folder (any packet with the same files and columns)

| # | Decision | Test |
|---|----------|------|
| F1 | Accepted without changing results: UTF-8 BOM, CRLF line endings, extra columns, reordered columns, whitespace around values and headers, lower-case codes, upper-case file names, and header-only files. | test_robustness::TestUnseenFolderVariants::*, TestHeaderOnlyAndSmallFolders::* |
| F2 | Results do not depend on company ids or on which other companies are present. A renamed subset gives the original rows, mapped. | test_robustness::TestUnseenFolderVariants::test_subset_with_renamed_ids |
| F3 | A missing folder, missing file, missing required column or empty file (no header) exits with code 2 and a message starting `error: `, never a traceback. | test_robustness::TestBrokenFolders::* |
| F4 | An unparseable value becomes empty and is reported as a `warning:`. It is not fatal. | test_robustness::TestHeaderOnlyAndSmallFolders::test_unparseable_value_is_a_warning_not_a_crash |
| F5 | Every cut lives in `billpay.config.Config`. Moving a cut moves only the companies it should. | test_config_change::* |

## Golden numbers on data/ (verified by both implementations)

1,200 rows: IMMATURE 300, ACTIVE 469, INSUFFICIENT_DATA 30, NOT_DUE 97, LAPSED 304
(two-payment rule). Under Annex 1's one-payment rule: ACTIVE 540, NOT_DUE 90, LAPSED 240.
The contribution sum is 7,791,420.78. 67 companies have an empty billpay_share_3m and
310 have an empty not_auto_matched_share_3m (test_golden.py).
