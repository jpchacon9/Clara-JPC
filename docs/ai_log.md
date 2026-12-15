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

## 6. Reviewed: a second AI tool's redesign of the web app
- **AI output.** A different AI coding tool rebuilt the interface and added five modules
  (`story.py`, `quality.py`, `experiment.py`, `i18n.py`, `openai_copilot.py`).
- **Check.** The five columns were compared before and after (identical on all 1,200 rows);
  every new number was traced back to `analysis.py` (454 / 94 / 60 / 90 / 30 / 240; A+F and C
  over 12 and 24 months); then each view was read in the browser.
- **What was wrong, and fixed.**
  - The company chart drew a percentage on the payment-count axis, so June's 100% showed as
    "10". It is now two charts, one scale each.
  - The retention chart's legend colored series by position, not by line: the offer line was
    labeled with the wrong color. The legend now takes each line's color.
  - The OpenAI copilot read `amount` and `from`/`to`, fields that do not exist (`amount_mxn`,
    `period_start`/`period_end`), so it sent the model nulls. A test now builds the payload from
    a real company and fails on an empty field.
  - The copilot endpoint had no rate limit, and any `?seed=` value was cached forever (memory
    grows per request). Both fixed and tested.
  - The CS list said "medianas" while including companies with a finance team under 3 (it also
    counts 51+ employees). The label now states the real rule.
  - The experiment's 9-per-arm sample had no power statement. The view now shows the real
    cohort (about 40 new mid companies a quarter) and that it can only detect about a 43-point
    effect on retention, which is why the primary readout is the leading indicator.
- **Result.** Kept the redesign and the modules; fixed the six defects above.

## 7. Session tools, traffic light and charts

- **Asked.** Build the tools for the live session (an unseen packet, a payment-incident desk
  without AI, a rehearsal of the live config change, the "what changes course" signals) and
  replace the hand-drawn SVG charts with a charting library.
- **Kept, after checking.** The synthetic packet keeps 720 of 1,200 companies with every id
  renamed, rows and columns shuffled, BOM and CRLF; all 720 come out with identical five
  columns (test). The incident desk's counts add up (rejected + never linked + by hand +
  automatic = payments; test).
- **Rejected or corrected.**
  - The first synthetic packet dropped companies but kept their payment allocations, so the
    loader warned about 13,231 orphan rows. Allocations now follow the kept payments.
  - The F traffic-light signal first said "baseline". Measured, only 4.0 new mid companies a
    month pay one by one at day 30 (of 13.6 new mid companies). Enrolling only those, F could
    not be read in a quarter, so the signal is "watch" and says to enrol every new mid company.
  - Chart library: Python plotting libraries (matplotlib, plotly) would add an install step and
    break "offline, one command". ECharts is vendored as one file, checked against the npm
    registry's sha512, and needs no change to the page's CSP: its only dynamic-code path is a
    fallback for browsers without `JSON.parse`. Its default tooltip uses inline styles, which
    the CSP blocks, so every tooltip is built from classes.
