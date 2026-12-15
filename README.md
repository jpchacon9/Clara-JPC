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
| `python3 -m billpay incident PAY-034186` | A payment incident without AI: a payment, bulk file (`BAT-`), supplier, company or `"PROV_A 2026-06-26"`; timeline, who is affected, how much, what to do |
| `python3 -m billpay whatif --set active_from=2026-06-01` | Rehearse the live change: who changes state if one cut of `config.py` moves, why, and which tests cover it (the file is not touched) |
| `python3 -m billpay synth --out out/synthetic --seed 7` | Writes a packet the app has never seen (ids renamed, rows and columns shuffled, BOM, CRLF, an unknown column) and checks the five columns come out the same |
| `python3 -m billpay tripwires` | The memo's "what changes course", measured: each signal, its threshold and what it triggers |
| `python3 -m billpay serve` | The web app on http://127.0.0.1:8000 |
| `python3 -m unittest discover -s tests` | The test suite (all of it, ~40 s) |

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

`python3 -m billpay serve` starts the web app. Charts use Apache ECharts, vendored in
`billpay/web/static/vendor/` (Apache-2.0, integrity checked against the npm registry when added),
so the app still runs offline and installs nothing. Its twelve views are:
- **Panorama:** the case's nine findings as slides on a navy stage (autoplay, arrows, keyboard and a scrubber), with a segment slicer (whole portfolio, FIN0_120 offer, mid-size, small) that recomputes the KPI strip and the live slides with the same rules as the memo (`billpay/highlights.py`, `/api/highlights?segment=`). Below: the inactivity breakdown, cohort curves, portfolio states and key findings.
- **Decisión:** a simulator of the memo's investment model. Move its assumptions (A's lapse cut,
  ship month, engineering weeks; C's volume, fee, credit cannibalisation) and see A + F and C on
  the same measure at 12 and 24 months, with payback month. A test pins that the defaults give the
  memo's numbers.
- **Semáforo:** the memo's conditions for changing course, each measured monthly with its
  threshold and what crossing it triggers.
- **Compañías / Ficha:** filters for state, offer, channel and team size, sortable measures, account activity, rule explanations, and link suggestions.
- **Riesgo y alertas:** the early-warning model (below), its validation on unseen companies, and
  the alerts to work before the next month-end close, with a text summary CS can copy.
- **Prioridad CS:** a deterministic worklist ranked by money at risk and payment friction.
- **Incidente:** the payment-incident desk (same as the `incident` command), deterministic.
- **Cobertura:** row counts, source coverage periods, missing critical values, and loader warnings.
- **Experimento:** the A/F retention protocol with a reproducible balanced historical sample plan,
  plus the real (prospective) cohort size and the smallest effect it can detect.
- **Evaluación:** a backtest of the suggester against links customers made by hand.
- **Ensayo:** rehearse the session: move a cut and see who changes state and which tests cover it;
  generate an unseen packet and check that every company keeps its five columns.

Suggestion decisions and experiment follow-up fields are saved in the current browser's local
storage and can be exported to CSV. They are not shared with other users or stored by the server.
The sample plan is marked historical and does not estimate a treatment effect.

The header has an **ES / EN** switch (Spanish by default; the server translates its generated text
and never the five review columns) and a **light / dark** theme switch. Both are remembered in the
browser.

**Two optional AI copilots.** Neither touches the five review columns, and with no key both fall
back to deterministic answers built from the same data, so the app still runs offline.

| | Company copilot (in the company view) | Portfolio copilot (header button) |
|---|---|---|
| Provider | OpenAI Responses API, stdlib HTTP | Claude (Anthropic SDK, optional package) |
| Enable with | `OPENAI_API_KEY` (`OPENAI_MODEL` overrides the default name) | `ANTHROPIC_API_KEY` (`COPILOT_MODEL`, `COPILOT_EFFORT`) |
| Sees | one company's aggregate profile, reasons, coverage, monthly metrics; no company, payment or invoice ids | the key findings and analysis metrics, the CS worklist top 15 or the open company's story; no payment ids |
| Answers | one explanation per click | streamed; free questions about the portfolio, "who should CS call", "retention or collections" |

Both share one rate limit per client (10 questions per 10 minutes, 300 a day in total), keys stay
in server environment variables and never reach the browser, error messages never echo provider
text, and the models are told that data is data, not instructions. The Docker image installs the
Anthropic SDK; the local `python3 -m billpay serve` works without it. Locally, `pip install
anthropic` and then `ant auth login` (or set `ANTHROPIC_API_KEY`) to try the portfolio copilot
with a live model.

The overview connects the retention signal to the Provider A matching delay, then shows the A + F
decision, its experiment guardrails, capacity use and the same-horizon comparison with collections.
The investment figures come from the same deterministic analysis model used by the memo.

### Early-warning risk score (statistics, not AI)

`billpay/risk.py` is a logistic regression fitted in the standard library (Newton's method,
ridge penalty). No model API, no network.
- **Inputs:** only each company's first 30 days after activation (workflow, linking, funding,
  number of payments) and its signup profile. That is when CS can still act, and it keeps out the
  "stopped paying" signal itself.
- **Label:** LAPSED vs ACTIVE among matured companies; NOT_DUE and INSUFFICIENT_DATA are left out.
- **Validation:** a fixed 70/30 split by company id. On the 216 held-out companies: AUC 0.90 vs
  0.69 for a segment-only baseline; Brier 0.112 vs 0.212 for the average rate; calibration by
  bucket is shown in the app.
- **Explanation:** each score names the three factors that push it up, worded for the side the
  value is on (for example "pays little with its own funds").
- It is association, not cause, and it never changes the five review columns.

`billpay/alerts.py` turns it into this week's list: EARLY_RISK (new companies with a high score)
and FRICTION_RISING (the CS worklist), ranked by money at stake, due five business days before
the close. `billpay/simulator.py` is the decision simulator.

```
python3 -m billpay risk            # validation report + out/risk_scores.csv
python3 -m billpay alerts          # text digest for CS (--lang en)
python3 -m billpay simulate --set a_lapse_cut=0.04 --set c_cannibal=0
```

### Data and integration boundaries

This case app stays reproducible from the eight supplied CSVs and runs without network access.
It does not need a bank, ERP or Clara production connection; adding one would violate the case's
data boundary and make the demo harder to reproduce. The optional copilot is the only network call
and runs only when an operator requests an explanation. For a real production rollout, the next
dependency would be an authorized Clara data contract for payment status, provider detail arrival,
invoice matching and approval state, plus Clara identity and role controls. That is a future
integration boundary, not a third-party service to wire into this assignment.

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
billpay/story.py     the inactive -> really lapsed breakdown
billpay/quality.py   coverage and data-quality report
billpay/experiment.py  A/F sample plan and prospective power
billpay/risk.py      early-warning score (logistic regression, stdlib)
billpay/alerts.py    alerts before the month-end close
billpay/simulator.py A+F vs C with the memo's model and movable assumptions
billpay/tripwires.py the bet's traffic light (what would change course)
billpay/incident.py  payment incident desk (no AI)
billpay/whatif.py    move one cut of config.py and compare
billpay/synth.py     unseen packet generator + five-column check
billpay/i18n.py      Spanish for the server's generated text
billpay/copilot.py   portfolio copilot (Claude), validation, rate limit, deterministic fallback
billpay/openai_copilot.py  company copilot (OpenAI)
billpay/web/         stdlib HTTP server + one page (no CDN: ECharts and the Geist / Source Serif 4 fonts, OFL, are vendored; en.js holds the English UI; brand.css holds the Clara look)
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
2. Set the environment variables `APP_USER` and `APP_PASS` (12+ characters). A server bound
   beyond localhost **fails closed**: without both, or with a shorter password, every route
   except `/healthz` answers 503 and no data is served.
3. Map the domain to port `8000` and enable HTTPS (Let's Encrypt). `/healthz` is open, for
   the health check.
4. Turn on auto-deploy, so a merge to `main` redeploys.

**Security in prod:**
- HTTPS (HSTS when the proxy says HTTPS). Browsers get a branded sign-in screen (no native
  popup); a correct sign-in sets a random session token in an `HttpOnly; Secure;
  SameSite=Strict` cookie that expires in 12 h, and cross-site sign-ins are refused. Scripts
  and CI can still send basic-auth up front. Credentials are compared in constant time.
- Fails closed when public without good credentials; 10 failed sign-ins per client in 15
  minutes lock that client for the rest of the window (429).
- Text responses are gzipped on request; vendored assets are cached a day, API answers never.
- On start the server warms its own caches for the first views, so the first visitor waits
  less; the page shows a progress bar and skeletons while anything loads.
- **ZIP uploads:**
  - capped at 20 MB compressed and 200 MB expanded;
  - only the eight expected file names are read, and paths inside the ZIP are ignored;
  - processed in a temporary folder that is deleted at once; nothing in them is executed.
- A strict Content-Security-Policy, and no external scripts.
- The container runs as a non-root user, with code and data read-only.
- Logs carry the route and status only, never company data.
- CSV exports neutralise formula injection in text cells.
