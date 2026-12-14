# AI log: what AI produced, what I checked, what I threw away

AI (Claude) helped write the code, the analysis and the drafts. Nothing in the app calls a
model at run time: the five columns, the suggester and the worklist are deterministic rules.
This log lists the AI outputs that mattered and what happened to each one.

## 1. Thrown away: "Provider A bulk files cause the mid-size churn"
- **AI output.** The first pass found that bulk payments on Provider A go unlinked 25% of the
  time (vs 13% on Provider B), that lapsed mid companies skew to own funds (which go through
  Provider A), and concluded "Provider A bulk files cause the churn". That points at option E.
- **Check.** Lapse split by how each company paid in its first 90 days.
- **Result.** Wrong. Mid companies that used Provider A bulk heavily retain **90%** (lapse 10%,
  n=68). What predicts lapse is paying one by one (single-led mid lapse 91%) and, among bulk
  users, files without the invoice UUID. Provider A matters only through the matcher, which
  links 25% of its unreferenced payments vs 56% on Provider B.
- **Consequence.** E is out of the bet; A's UUID template and the retry on Provider A's next-day
  file go in. (`docs/analysis.md` section 3)

## 2. Checked and re-framed: the suggester's 100% backtest
- **AI output.** The match suggester scores 100% precision@1 against the 2,526 payments
  customers linked by hand, on a holdout too.
- **Check.** Why is it perfect? In this packet no company has two open invoices with the same
  amount, so every replayed payment had exactly one candidate.
- **Result.** The number is true but proves little about ranking. It is not a headline. What
  it does show matters more: the information to link these payments was there all along. The
  current matcher fails because it tries once, at provider confirmation, before Provider A's
  per-payment detail exists. That makes "retry when the detail file arrives" (A stage 1)
  cheap and low-risk. (`python3 -m billpay eval`, `docs/memo.md`)

## 3. Corrected: numbers in the first analysis pass
An independent recomputation changed several first-pass figures. For example:

| Claim | First pass | Corrected |
|---|---|---|
| Offer companies credit-funded | "80%" | 73% by count, 66% by amount |
| Mid lapse when > 20% of first-90-day payments are unlinked | 64% | 68% (64% was ">= 20%") |
| An active mid company per month | MXN 7.5k | MXN 8.0k |

The memo uses only numbers that `tests/test_memo_numbers.py` recomputes from the data.

## 4. Kept, with its weakness stated: the investment model
- **AI output.** A model that puts options A-F on one measure: 12-month contribution minus
  cost, with an engineer-week at MXN 28k.
- **Check.** Each assumption was read. The biggest one is mine to defend: A lowers new mid
  lapse from 36.6% to 28%, the rate of mid companies whose payments link well. That is an
  observed rate, not a measured effect of A. That is exactly why F (a held-out experiment) is
  part of the bet, and why A's stage 2 is gated on it.
- **Result.** Kept. Under this measure nothing repays in 12 months, and the memo says so
  rather than hiding it.

## 5. Guardrail: the five columns are implemented twice
- **AI output.** `billpay/review.py`.
- **Check.** A second, independent implementation, `tests/reference_review.py`, written from
  Annex 1 without reading the first. The two agree on all 1,200 rows of the packet and on
  random synthetic packets with timestamps placed at every window edge. Moving any cut by one
  second makes the comparison fail, so it can catch real errors.
- **Result.** No difference found. The interpretation decisions are in `docs/assumptions.md`,
  each pinned by a test.
