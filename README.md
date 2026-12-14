# BillPay Mexico: company review

Reads the eight CSV files of the case packet and writes `company_review.csv`, the five columns
of Annex 1. It also has a small feature to act on the bet, a match suggester with an at-risk
worklist for Customer Success, and a web app to explore all of it.

- Python 3.9 or newer, **standard library only**: nothing to install.
- Runs offline.
- No model at run time: every output is deterministic.

The memo is [`docs/memo.md`](docs/memo.md).

## One command

```sh
python3 -m billpay review --data data --out company_review.csv
# or: ./run.sh data company_review.csv      (or just: python3 -m billpay)
```

On the packet it writes 1,200 rows in about 2 seconds: ACTIVE 540, IMMATURE 300, LAPSED 240,
NOT_DUE 90, INSUFFICIENT_DATA 30.

If a file or a required column is missing, it stops with `error: …` and exit code 2. It never
writes a partial result. Values it cannot parse are reported as warnings.

## Everything else

| Command | What it does |
|---|---|
| `python3 -m billpay company CMP-10749` | What happened to one company: profile, the rule that decided its state, month by month, coverage, matching, a plain-English story |
| `python3 -m billpay suggest --out out/suggestions.csv` | For every settled payment not linked automatically: the invoice(s) it most likely paid, with confidence and reason |
| `python3 -m billpay eval` | Backtests the suggester against the links customers made by hand (their own links hidden first) |
| `python3 -m billpay atrisk --out out/at_risk.csv` | Active mid-size companies whose payments are going unlinked, with the next action for CS |
| `python3 -m billpay analysis --out out` | Every number behind the memo: `out/analysis.json`, `out/analysis.md`, `out/interviews.md` |
| `python3 -m billpay serve` | The web app on http://127.0.0.1:8000 |
| `python3 -m unittest discover -s tests` | The test suite (140 tests, ~35 s) |

All commands take `--data <folder>`; the default is `./data`.

## The feature: link suggestions and the at-risk worklist

- **The bet is option A:** link every payment to its invoices.
- **The worklist** finds the active mid-size companies whose payments are going unlinked, the
  profile that lapsed most.
- **For each payment not linked automatically, the suggester** proposes the invoice or invoices
  it paid: an exact amount, several invoices of one supplier, or part of one. Each suggestion
  comes with a confidence and a reason.
- **People decide:** in the web app a CS agent opens the company, accepts or rejects each
  suggestion, and exports the decisions. Nothing is linked automatically.
- **Backtest:** `eval` replays the 2,526 payments that customers linked by hand, with their
  links hidden. The packet has no repeated amounts inside a company, so the score is very high.
  See `docs/ai_log.md` for why that is not the point.

## Web app

`python3 -m billpay serve` starts the web app. It has five tabs:
- **Overview:** the states, the dashboard curve against the corrected one, and the key findings.
- **Review:** the five columns with filters and a CSV download.
- **Company:** the story of one company plus its suggested links.
- **At-risk.**
- **Evals.**

**Run on new data (ZIP)** reviews a folder you upload as a ZIP of the eight CSVs. Every tab then
shows that dataset. It is kept in memory only.

## How the code is laid out

```
billpay/config.py    every cut and window of Annex 1, in one place
billpay/io.py        loads and validates the eight files (BOM, CRLF, extra columns, codes in any case)
billpay/review.py    the five columns, one function per rule, with a reason for each state
billpay/matching.py  suggester + backtest
billpay/atrisk.py    CS worklist
billpay/company.py   one company's story
billpay/analysis.py  the numbers behind the memo
billpay/web/         stdlib HTTP server + one page (no external scripts)
tests/               unittest suite, including an independent reference implementation
docs/                memo, assumptions, analysis, interviews, AI log
```

## Trust and verification

- **The five columns are implemented twice.** `tests/reference_review.py` was written from
  Annex 1 without reading `billpay/review.py`. The two must agree on every row of the packet
  and of random synthetic packets with timestamps on every window edge.
- **Rules:** a test per rule and per edge case, for example activation at exactly
  2026-01-08 00:00:00, a payment at 23:59:59, a one-day coverage gap, a payment with both AUTO
  and MANUAL links, and rounding.
- **Unseen data:** BOM, CRLF, extra and reordered columns, lower-case codes, header-only files,
  a renamed subset of companies, and missing files or columns, which exit 2 with a clear
  message.
- **Golden numbers** pin the packet's counts and totals.
- **Interpretation decisions:** every one is in [`docs/assumptions.md`](docs/assumptions.md),
  each pointing to the test that pins it.
- **The memo can't drift from the data:** every number in it is recomputed by
  `tests/test_memo_numbers.py`.
- **Live change:** every date cut lives in `billpay/config.py`, and
  `tests/test_config_change.py` shows what moving one does.
- **CI** (GitHub Actions) runs the command, the tests and the suggester's quality gate on
  Python 3.9 and 3.12. It then builds the Docker image and smoke-tests it.

## Environments

| | Where | Branch | How |
|---|---|---|---|
| dev | your machine | `dev` | `python3 -m billpay serve` (no auth) |
| prod | EasyPanel (Docker) | `main` | auto-deploy from GitHub, basic-auth |

**Deploying prod on EasyPanel:**
1. Create an App service with source GitHub `jpchacon9/Clara-JPC`, branch `main`, build type
   Dockerfile.
2. Set the environment variables `APP_USER` and `APP_PASS`. The app requires basic-auth when
   both are set.
3. Map the domain to port `8000` and enable HTTPS (Let's Encrypt). `/healthz` is open, for
   the health check.
4. Turn on auto-deploy, so a merge to `main` redeploys.

**Security in prod:**
- HTTPS, and basic-auth compared in constant time.
- **ZIP uploads:**
  - capped at 20 MB compressed and 200 MB expanded;
  - only the eight expected file names are read, and paths inside the ZIP are ignored;
  - processed in a temporary folder that is deleted at once; nothing in them is executed.
- A strict Content-Security-Policy, and no external scripts.
- The container runs as a non-root user, with code and data read-only.
- Logs carry the route and status only, never company data.
- CSV exports neutralise formula injection in text cells.
