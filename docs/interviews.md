# Interviews E01-E12 against the data (generated)

Each interview's company in the packet: what the data shows and whether it supports the quote. Quotes translated from Spanish. Source: `analysis.json` -> `interviews`.

## E01 CMP-10749: supports, with a twist

> Finance manager, healthcare, 51-250. 'At first we paid a lot through BillPay. Over time the accountant preferred that we go back to the bank portal, and we did.'

- Called 2026-06-08, CS status 'No payments since March'. **State LAPSED**, segment small, offer none, channel ACCOUNTANT, 51-250 employees, finance team 2, ERP DESKTOP_ERP, own-funds account Y, credit line MXN 1.20M.
- Activated 2025-11-20, 29 settled payments, last 2026-03-24 17:43:44; first-30-day workflow single-led. billpay_share_3m 0%, not_auto_matched_share_3m n/a, contribution_3m MXN 0.
- Coverage: SAT_SYNC 2025-11-20..2026-07-05 COMPLETE . Obligations: {'SUPPLIER_INVOICE': 86}. OUTSIDE known via: {'SUPPLIER_RECEIPT': 23}. Matching sessions: 3 (184 min).

| quarter | payments | origin | Prov A | own funds | not auto | bulk/file | BillPay share (due) |
|---|---|---|---|---|---|---|---|
| 2025Q4 | 13 | SINGLE 8, INVOICES_MODULE 4, BULK_FILE 1 | 77% | 77% | 0% | 1.0 | 71% |
| 2026Q1 | 16 | SINGLE 4, INVOICES_MODULE 4, BULK_FILE 8 | 81% | 81% | 38% | 1.6 | 71% |

**Reading.** LAPSED, last payment 2026-03-24 17:43:44. Not an offer company (ACCOUNTANT channel), 51-250 employees but finance team 2, so it sits in 'small' by team size. In 2026Q1 it moved to Provider A bulk files and its not-auto share rose to 37.5% before it stopped; BillPay share of what it paid fell from 71.0% to 0.0%. The accountant's preference is the stated reason; rising manual linking right before leaving is what the data adds.

## E02 CMP-10041: supports; the friction is in its ERP, not in Clara's matching

> Controller, manufacturing, 251+. 'The financing was useful. But Clara payments did not show up linked to the invoices in our ERP and we had to key them by hand. With our volume it does not work. It was not the price.'

- Called 2026-06-09, CS status 'No payments for months'. **State LAPSED**, segment mid, offer none, channel SALES, 251+ employees, finance team 3, ERP DESKTOP_ERP, own-funds account Y, credit line MXN 3.65M.
- Activated 2025-01-21, 35 settled payments, last 2025-08-08 14:00:28; first-30-day workflow single-led. billpay_share_3m 0%, not_auto_matched_share_3m n/a, contribution_3m MXN 0.
- Coverage: ERP_SYNC 2025-01-21..2026-07-05 COMPLETE . Obligations: {'SUPPLIER_INVOICE': 161}. OUTSIDE known via: {'ERP_SYNC': 96}. Matching sessions: 0 (0 min).

| quarter | payments | origin | Prov A | own funds | not auto | bulk/file | BillPay share (due) |
|---|---|---|---|---|---|---|---|
| 2025Q1 | 14 | SINGLE 10, INVOICES_MODULE 3, BULK_FILE 1 | 64% | 64% | 0% | 1.0 | 56% |
| 2025Q2 | 17 | SINGLE 7, INVOICES_MODULE 2, BULK_FILE 8 | 47% | 47% | 18% | 1.6 | 70% |
| 2025Q3 | 4 | INVOICES_MODULE 1, BULK_FILE 3 | 0% | 0% | 0% | 3.0 | 14% |

**Reading.** LAPSED mid company (251+, team 3, DESKTOP_ERP, obligations via ERP_SYNC), last payment 2025-08-08 14:00:28: it left in 2025, before Fintech A's free SPEI, consistent with 'it was not the price'. Its first 30 days were single-led. Inside Clara most payments were linked (not-auto 0-18% by quarter, no matching sessions), so the double keying it describes is in the ERP: Clara links did not flow back. That points at B (or an export of links) more than at A.

## E03 CMP-10659: supports

> Owner, healthcare, 11-50. 'We came for the no-fee financing promotion. When it ended it made no sense: for normal payments I use my bank, which does not charge. And a fintech no longer charges for transfers.'

- Called 2026-06-09, CS status 'No payments since February'. **State LAPSED**, segment offer, offer FIN0_120, channel SALES, 11-50 employees, finance team 1, ERP SPREADSHEET, own-funds account Y, credit line MXN 390k.
- Activated 2025-10-24, 5 settled payments, last 2026-02-02 17:39:25; first-30-day workflow single-led. billpay_share_3m 0%, not_auto_matched_share_3m n/a, contribution_3m MXN 0.
- Coverage: SAT_SYNC 2025-10-24..2026-07-05 COMPLETE . Obligations: {'SUPPLIER_INVOICE': 58}. OUTSIDE known via: {'SUPPLIER_RECEIPT': 27}. Matching sessions: 0 (0 min).

| quarter | payments | origin | Prov A | own funds | not auto | bulk/file | BillPay share (due) |
|---|---|---|---|---|---|---|---|
| 2025Q4 | 3 | SINGLE 2, INVOICES_MODULE 1 | 0% | 0% | 0% |  | 10% |
| 2026Q1 | 2 | SINGLE 1, INVOICES_MODULE 1 | 0% | 0% | 0% |  | 29% |

**Reading.** LAPSED FIN0_120 company, finance team 1, 5 payments in total, all credit-funded, last on 2026-02-02 17:39:25, in the last weeks of its offer (ended 2026-02-21). BillPay paid only 10%-29% of its invoices even during the offer. It came for free financing; the 'fintech that does not charge' is a reason it gives, but it stopped paying in February, before Fintech A's April change.

## E04 CMP-10888: supports

> Administrator, logistics, 11-50. 'I used it little, for an invoice a month. I stopped needing it.'

- Called 2026-06-10, CS status 'No payments since April'. **State LAPSED**, segment offer, offer FIN0_120, channel SELF_SERVE, 11-50 employees, finance team 1, ERP SPREADSHEET, own-funds account N, credit line MXN 290k.
- Activated 2025-12-27, 5 settled payments, last 2026-04-15 08:40:32; first-30-day workflow single-led. billpay_share_3m 0%, not_auto_matched_share_3m 0%, contribution_3m MXN -36.
- Coverage: SAT_SYNC 2025-12-27..2026-07-05 COMPLETE . Obligations: {'SUPPLIER_INVOICE': 56}. OUTSIDE known via: {'SUPPLIER_RECEIPT': 26}. Matching sessions: 2 (99 min).

| quarter | payments | origin | Prov A | own funds | not auto | bulk/file | BillPay share (due) |
|---|---|---|---|---|---|---|---|
| 2025Q4 | 1 | SINGLE 1 | 100% | 0% | 100% |  | 100% |
| 2026Q1 | 3 | SINGLE 2, INVOICES_MODULE 1 | 100% | 0% | 33% |  | 35% |
| 2026Q2 | 1 | INVOICES_MODULE 1 | 100% | 0% | 0% |  | 0% |

**Reading.** Offer company, self-serve, team 1, no own-funds account; 5 payments in six months (about one a month), last 2026-04-15 08:40:32, days before its offer ended (2026-04-26). LAPSED: obligations kept arriving (it has suppliers) but it pays them outside.

## E05 CMP-10076: supports; price here means low usage, not Fintech A

> Owner, retail, 1-10. 'It was expensive for how little we used it, and the new accountant prefers to do everything from the bank.'

- Called 2026-06-11, CS status 'No payments for months'. **State LAPSED**, segment small, offer none, channel SALES, 1-10 employees, finance team 2, ERP CLOUD_ERP, own-funds account Y, credit line MXN 190k.
- Activated 2025-02-09, 16 settled payments, last 2025-05-17 12:39:06; first-30-day workflow single-led. billpay_share_3m 0%, not_auto_matched_share_3m n/a, contribution_3m MXN 0.
- Coverage: ERP_SYNC 2025-02-09..2026-07-05 COMPLETE . Obligations: {'SUPPLIER_INVOICE': 101}. OUTSIDE known via: {'ERP_SYNC': 52}. Matching sessions: 0 (0 min).

| quarter | payments | origin | Prov A | own funds | not auto | bulk/file | BillPay share (due) |
|---|---|---|---|---|---|---|---|
| 2025Q1 | 10 | SINGLE 8, INVOICES_MODULE 2 | 40% | 40% | 0% |  | 94% |
| 2025Q2 | 6 | SINGLE 4, INVOICES_MODULE 2 | 67% | 67% | 17% |  | 57% |

**Reading.** Small company (1-10 employees), 16 payments, last 2025-05-17 12:39:06. It left in May 2025, a year before Fintech A's free SPEI. Its obligations kept arriving via ERP_SYNC and were paid OUTSIDE. MXN 9 per payment on a handful of payments is what 'expensive for how little we used it' means; the new accountant moved it to the bank.

## E06 CMP-10088: supports: an at-risk active mid company

> AP lead, food and beverage, 251+. 'We continue, but this quarter close got complicated. We now put more payments in each bulk file and end up linking payments by hand. If it goes on we will review it with the director.'

- Called 2026-06-12, CS status 'Pays every month'. **State ACTIVE**, segment mid, offer none, channel ACCOUNTANT, 251+ employees, finance team 5, ERP CLOUD_ERP, own-funds account Y, credit line MXN 3.25M.
- Activated 2025-02-13, 102 settled payments, last 2026-07-04 15:22:01; first-30-day workflow mixed. billpay_share_3m 78%, not_auto_matched_share_3m 24%, contribution_3m MXN 15k.
- Coverage: SAT_SYNC 2025-02-13..2026-07-05 COMPLETE . Obligations: {'SUPPLIER_INVOICE': 141}. OUTSIDE known via: {'MARKED_PAID_BY_USER': 27, 'SUPPLIER_RECEIPT': 3}. Matching sessions: 6 (383 min).

| quarter | payments | origin | Prov A | own funds | not auto | bulk/file | BillPay share (due) |
|---|---|---|---|---|---|---|---|
| 2025Q1 | 11 | SINGLE 3, INVOICES_MODULE 5, BULK_FILE 3 | 36% | 36% | 9% | 1.5 | 50% |
| 2025Q2 | 17 | SINGLE 2, INVOICES_MODULE 9, BULK_FILE 6 | 59% | 59% | 0% | 1.5 | 70% |
| 2025Q3 | 16 | INVOICES_MODULE 8, BULK_FILE 8 | 56% | 56% | 0% | 1.6 | 100% |
| 2025Q4 | 21 | INVOICES_MODULE 13, BULK_FILE 8 | 24% | 24% | 5% | 1.33 | 70% |
| 2026Q1 | 15 | INVOICES_MODULE 6, BULK_FILE 9 | 40% | 40% | 27% | 1.5 | 82% |
| 2026Q2 | 21 | SINGLE 2, INVOICES_MODULE 7, BULK_FILE 12 | 81% | 81% | 24% | 3.0 | 78% |
| 2026Q3 | 1 | INVOICES_MODULE 1 | 0% | 0% | 0% |  | 100% |

**Reading.** ACTIVE mid company (251+, team 5), the E06 story is in the data: in 2026Q2 it moved payments to Provider A bulk files (own funds 81% of payments), bulk payments per file went 2025Q4 1.3 -> 2026Q1 1.5 -> 2026Q2 3.0, and its not-auto share is 24% in Apr-Jun 2026 (24% in 2026Q2) against single digits in 2025. 6 matching sessions, 383 minutes. It is on the rising-unlinked list.

## E07 CMP-10048: supports: the retention pattern

> Controller, education, 51-250. 'We uploaded the layout as the accountant asked from the start and close gives us no problems. We would like to pay at 60 days without asking for a higher line.'

- Called 2026-06-15, CS status 'Pays every month'. **State ACTIVE**, segment small, offer none, channel ACCOUNTANT, 51-250 employees, finance team 2, ERP DESKTOP_ERP, own-funds account N, credit line MXN 4.15M.
- Activated 2025-01-27, 106 settled payments, last 2026-06-23 17:00:37; first-30-day workflow bulk-led. billpay_share_3m 94%, not_auto_matched_share_3m 0%, contribution_3m MXN 39k.
- Coverage: ERP_SYNC 2025-01-27..2026-07-05 COMPLETE . Obligations: {'SUPPLIER_INVOICE': 144}. OUTSIDE known via: {'ERP_SYNC': 26}. Matching sessions: 0 (0 min).

| quarter | payments | origin | Prov A | own funds | not auto | bulk/file | BillPay share (due) |
|---|---|---|---|---|---|---|---|
| 2025Q1 | 12 | SINGLE 1, BULK_FILE 11 | 0% | 0% | 8% | 1.57 | 82% |
| 2025Q2 | 21 | SINGLE 3, BULK_FILE 18 | 0% | 0% | 5% | 2.57 | 86% |
| 2025Q3 | 16 | SINGLE 2, BULK_FILE 14 | 0% | 0% | 6% | 2.33 | 59% |
| 2025Q4 | 22 | SINGLE 2, BULK_FILE 20 | 0% | 0% | 0% | 3.33 | 79% |
| 2026Q1 | 14 | SINGLE 1, BULK_FILE 13 | 0% | 0% | 7% | 1.86 | 66% |
| 2026Q2 | 21 | SINGLE 3, BULK_FILE 18 | 0% | 0% | 0% | 3.0 | 94% |

**Reading.** ACTIVE, bulk-led from day one through Provider B with the UUID in the file: not-auto 0% in Apr-Jun 2026, BillPay share 94%, contribution MXN 38,796 in three months. Credit-funded only (no own-funds account); the ask (60-day terms) is a credit ask. Team of 2 with 51-250 employees: team size undercounts its AP function.

## E08 CMP-10818: supports

> Owner, healthcare, 11-50. 'I pay four or five suppliers a month, almost always one by one. Having the card and the payments in one place is useful.'

- Called 2026-06-16, CS status 'Pays every month'. **State ACTIVE**, segment offer, offer FIN0_120, channel SELF_SERVE, 11-50 employees, finance team 1, ERP CLOUD_ERP, own-funds account Y, credit line MXN 160k.
- Activated 2025-12-08, 31 settled payments, last 2026-06-24 09:58:49; first-30-day workflow single-led. billpay_share_3m 95%, not_auto_matched_share_3m 7%, contribution_3m MXN 1.7k.
- Coverage: SAT_SYNC 2025-12-08..2026-07-05 COMPLETE . Obligations: {'SUPPLIER_INVOICE': 34}. OUTSIDE known via: {'MARKED_PAID_BY_USER': 2}. Matching sessions: 3 (142 min).

| quarter | payments | origin | Prov A | own funds | not auto | bulk/file | BillPay share (due) |
|---|---|---|---|---|---|---|---|
| 2025Q4 | 3 | SINGLE 2, INVOICES_MODULE 1 | 33% | 33% | 0% |  | 100% |
| 2026Q1 | 14 | SINGLE 13, INVOICES_MODULE 1 | 86% | 86% | 14% |  | 86% |
| 2026Q2 | 14 | SINGLE 12, INVOICES_MODULE 2 | 79% | 79% | 7% |  | 95% |

**Reading.** ACTIVE offer company that stayed: single payments (about 14 per quarter, i.e. 4-5 a month), mostly own funds through Provider A, BillPay share 95%. Small and simple; single-led works for small companies (small single-led lapse ~9%).

## E09 CMP-10062: supports: a false 'inactive'

> Office manager, manufacturing, 11-50. 'Here we only pay RCV and INFONAVIT, every two months. The accountant pays suppliers from the bank.'

- Called 2026-06-17, CS status 'Pays every two months'. **State ACTIVE**, segment small, offer none, channel ACCOUNTANT, 11-50 employees, finance team 2, ERP SPREADSHEET, own-funds account Y, credit line MXN 680k.
- Activated 2025-01-16, 9 settled payments, last 2026-05-13 11:25:16; first-30-day workflow inbox-led. billpay_share_3m 40%, not_auto_matched_share_3m 0%, contribution_3m MXN 1.4k.
- Coverage: SAT_SYNC 2025-01-16..2026-07-05 COMPLETE . Obligations: {'GOV_RCV_INFONAVIT': 9, 'SUPPLIER_INVOICE': 17}. OUTSIDE known via: {'MARKED_PAID_BY_USER': 9, 'SUPPLIER_RECEIPT': 3}. Matching sessions: 0 (0 min).

| quarter | payments | origin | Prov A | own funds | not auto | bulk/file | BillPay share (due) |
|---|---|---|---|---|---|---|---|
| 2025Q1 | 2 | SCHEDULED 2 | 0% | 50% | 0% |  | 83% |
| 2025Q2 | 1 | SCHEDULED 1 | 0% | 0% | 0% |  | 80% |
| 2025Q3 | 2 | SCHEDULED 2 | 0% | 0% | 0% |  | 85% |
| 2025Q4 | 1 | SCHEDULED 1 | 0% | 0% | 0% |  | 73% |
| 2026Q1 | 2 | SCHEDULED 2 | 0% | 0% | 0% |  | 58% |
| 2026Q2 | 1 | SCHEDULED 1 | 0% | 0% | 0% |  | 40% |

**Reading.** ACTIVE under Annex 1 (paid in May) but the dashboard calls it inactive in even months: it pays only SCHEDULED RCV/INFONAVIT every two months (9 payments in total). Its suppliers are paid OUTSIDE by the accountant (BillPay share 40%).

## E10 CMP-10392: supports: not lost, nothing due

> Administrator, construction, 11-50. 'We work by project: with a project we pay a lot, without one nothing. We are between projects now.'

- Called 2026-06-18, CS status 'No payments since January'. **State NOT_DUE**, segment small, offer none, channel SELF_SERVE, 11-50 employees, finance team 2, ERP NONE, own-funds account Y, credit line MXN 650k.
- Activated 2025-07-24, 17 settled payments, last 2026-01-23 08:01:15; first-30-day workflow single-led. billpay_share_3m n/a, not_auto_matched_share_3m n/a, contribution_3m MXN 0.
- Coverage: SAT_SYNC 2025-07-24..2026-07-05 COMPLETE . Obligations: {'SUPPLIER_INVOICE': 20}. OUTSIDE known via: {'SUPPLIER_RECEIPT': 2}. Matching sessions: 1 (56 min).

| quarter | payments | origin | Prov A | own funds | not auto | bulk/file | BillPay share (due) |
|---|---|---|---|---|---|---|---|
| 2025Q3 | 7 | SINGLE 5, INVOICES_MODULE 2 | 57% | 57% | 0% |  | 78% |
| 2025Q4 | 5 | SINGLE 3, INVOICES_MODULE 2 | 100% | 100% | 20% |  | 69% |
| 2026Q1 | 5 | SINGLE 3, INVOICES_MODULE 2 | 100% | 100% | 20% |  | 100% |

**Reading.** NOT_DUE: no obligation due in April-June 2026; last payment 2026-01-23 08:01:15. Construction, paid 69% of its invoices through BillPay while it had them.

## E11 CMP-10701: supports: seasonal

> Administrator, education, 11-50. 'We are a school. We buy heavily before each school year and pay little the rest of the year.'

- Called 2026-06-19, CS status 'Pays from time to time'. **State NOT_DUE**, segment offer, offer FIN0_120, channel SELF_SERVE, 11-50 employees, finance team 1, ERP CLOUD_ERP, own-funds account N, credit line MXN 680k.
- Activated 2025-11-07, 17 settled payments, last 2026-04-09 16:54:19; first-30-day workflow single-led. billpay_share_3m 75%, not_auto_matched_share_3m 0%, contribution_3m MXN 1.3k.
- Coverage: ERP_SYNC 2025-11-07..2026-07-05 COMPLETE . Obligations: {'SUPPLIER_INVOICE': 21}. OUTSIDE known via: {'ERP_SYNC': 3}. Matching sessions: 1 (41 min).

| quarter | payments | origin | Prov A | own funds | not auto | bulk/file | BillPay share (due) |
|---|---|---|---|---|---|---|---|
| 2025Q4 | 10 | SINGLE 10 | 0% | 0% | 20% |  | 93% |
| 2026Q1 | 4 | SINGLE 1, INVOICES_MODULE 3 | 0% | 0% | 0% |  | 100% |
| 2026Q2 | 3 | SINGLE 1, INVOICES_MODULE 2 | 0% | 0% | 0% |  | 75% |

**Reading.** NOT_DUE school: heavy payments in 2025Q4 (also its free-financing months: offer until 2026-03-07), few since; last payment 2026-04-09 16:54:19; only one month of April-June 2026 had anything due. BillPay share of what it did pay: 75%.

## E12 CMP-10019: supports, partly

> Owner, manufacturing, 1-10. 'We changed accounting firm in April and I think the SAT connection was lost. I do not know if they reconnected it. The firm makes the payments now.'

- Called 2026-06-22, CS status 'No payments since February'. **State INSUFFICIENT_DATA**, segment small, offer none, channel ACCOUNTANT, 1-10 employees, finance team 1, ERP SPREADSHEET, own-funds account Y, credit line MXN 280k.
- Activated 2025-01-10, 46 settled payments, last 2026-02-26 13:54:42; first-30-day workflow single-led. billpay_share_3m n/a, not_auto_matched_share_3m n/a, contribution_3m MXN 0.
- Coverage: SAT_SYNC 2025-01-10..2026-04-15 COMPLETE ; SAT_SYNC 2026-04-16..2026-07-05 DISCONNECTED AUTH_EXPIRED. Obligations: {'SUPPLIER_INVOICE': 61}. OUTSIDE known via: {'SUPPLIER_RECEIPT': 9}. Matching sessions: 1 (46 min).

| quarter | payments | origin | Prov A | own funds | not auto | bulk/file | BillPay share (due) |
|---|---|---|---|---|---|---|---|
| 2025Q1 | 11 | SINGLE 9, INVOICES_MODULE 2 | 64% | 64% | 0% |  | 93% |
| 2025Q2 | 10 | SINGLE 9, INVOICES_MODULE 1 | 90% | 90% | 30% |  | 87% |
| 2025Q3 | 6 | SINGLE 5, INVOICES_MODULE 1 | 33% | 33% | 33% |  | 97% |
| 2025Q4 | 12 | SINGLE 9, INVOICES_MODULE 3 | 75% | 75% | 17% |  | 86% |
| 2026Q1 | 7 | SINGLE 4, INVOICES_MODULE 3 | 86% | 86% | 0% |  | 87% |

**Reading.** INSUFFICIENT_DATA: SAT coverage COMPLETE 2025-01-10-2026-04-15 ; DISCONNECTED 2026-04-16-2026-07-05 AUTH_EXPIRED. The disconnection matches the change of accounting firm in April. Its last payment (2026-02-26 13:54:42) predates it, so the firm taking over payments started earlier than the reconnection problem.

