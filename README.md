<p align="center">
  <img src="docs/readme/hero.svg" alt="BillPay Mexico retention radar: BillPay is not losing customers to price. It loses them at month-end close." width="100%">
</p>

<p align="center">
  <a href="#-run-it-in-one-command"><b>Run it</b></a> ·
  <a href="#-the-story-in-four-figures"><b>The story</b></a> ·
  <a href="#-the-app"><b>The app</b></a> ·
  <a href="#-architecture"><b>Architecture</b></a> ·
  <a href="#-how-we-know-its-right"><b>Verification</b></a> ·
  <a href="#-security"><b>Security</b></a> ·
  <a href="#-how-it-was-built-step-by-step"><b>Build log</b></a> ·
  <a href="docs/memo.md"><b>Memo</b></a>
</p>

This repository answers Clara's **BillPay Mexico** product case in two parts:

1. **The graded command.** It reads the eight CSV files of the case packet and writes
   `company_review.csv`, the five columns of Annex 1. It is deterministic, has no AI in it,
   and runs offline on Python 3.9+ with nothing to install.
2. **A decision app built on the same code.** It explains every number in the
   [one-page memo](docs/memo.md) (written under Annex 1's one-payment rule; the app runs the
   two-payment rule and says where the two differ), simulates the bet, warns Customer Success before the next
   month-end close, and works a payment incident without AI.

> [!NOTE]
> This is a **case study** for the BillPay Mexico Lead PM process. It is not an official Clara
> product. All data comes from the case packet.

---

## ⚡ Run it in one command

```sh
git clone https://github.com/jpchacon9/Clara-JPC && cd Clara-JPC
python3 -m billpay review --data data --out company_review.csv
```

On the packet it writes **1,200 rows in about 2 seconds**: ACTIVE 469 · IMMATURE 300 · LAPSED 304 ·
NOT_DUE 97 · INSUFFICIENT_DATA 30.

> [!IMPORTANT]
> **Live change: ACTIVE now needs two settled payments** created 1 May – 5 Jul, not one as in
> Annex 1. It is one value, `active_min_payments` in [`billpay/config.py`](billpay/config.py).
> 71 matured companies paid exactly once in the window and are no longer ACTIVE (64 LAPSED,
> 7 NOT_DUE); 53 of the 64 pay only the bimonthly RCV/INFONAVIT (paid mid-May, next due
> mid-July, after the cut). `python3 -m billpay whatif --set active_min_payments=1` shows the
> Annex 1 result (ACTIVE 540 · LAPSED 240 · NOT_DUE 90). The story, figures and memo below were
> written under Annex 1's one-payment rule.
>
> The churn analyses (friction, price, lost contribution, the risk model's labels) count as
> exits only the LAPSED with **no** payment since 1 May (240, 26.7%): the 64 that paid once have
> not stopped paying, so their outcome is unknown. The app says so wherever it shows them. Point `--data` at any folder with the eight files, including
one the app has never seen.

| Column | What it holds |
|---|---|
| `company_id` | one row per company in `companies.csv` |
| `retention_state` | the first of five ordered rules that applies (below) |
| `billpay_share_3m` | of the obligations due April–June and paid, the share by amount paid through BillPay rather than outside |
| `not_auto_matched_share_3m` | of the settled payments created April–June, the share with no AUTO link |
| `contribution_3m_mxn` | April–June contribution from `monthly_economics`, Decimal, `ROUND_HALF_UP` |

```mermaid
flowchart TD
    A([company]) --> R1["1 · activated on or after 2026-01-08?"]
    R1 -- yes --> IMM["IMMATURE"]
    R1 -- no --> R2["2 · 2+ settled payments created May 1 – Jul 5?"]
    R2 -- yes --> ACT["ACTIVE"]
    R2 -- no --> R3["3 · any day Apr–Jun outside a COMPLETE coverage period?"]
    R3 -- yes --> INS["INSUFFICIENT_DATA"]
    R3 -- no --> R4["4 · obligations due in fewer than 2 of Apr / May / Jun?"]
    R4 -- yes --> ND["NOT_DUE"]
    R4 -- no --> LAP["5 · LAPSED"]
    classDef q fill:#011131,stroke:#86ea63,color:#ffffff
    classDef good fill:#e8f8e1,stroke:#2e9b4a,color:#0b3d17
    classDef bad fill:#fde8e6,stroke:#d9574c,color:#5c1610
    classDef info fill:#e6edf8,stroke:#2a55a8,color:#0b2350
    class R1,R2,R3,R4 q
    class ACT good
    class LAP bad
    class IMM,INS,ND info
```

Every row also carries the reason that decided it, for example *"rule 4: only 1 of
2026-04/2026-05/2026-06 have an obligation due (2026-05)"*. Run
`python3 -m billpay company CMP-10749` to read one company's full story.

> [!TIP]
> Every cut and window lives in one file, [`billpay/config.py`](billpay/config.py).
> `python3 -m billpay whatif --set active_from=2026-06-01` shows who would change state, and
> why, before the file is touched. That is the live change, rehearsed.

---

## 📖 The story in four figures

Each figure is drawn from the data by [`tools/readme_assets.py`](tools/readme_assets.py) with
the app's own analysis code, so the README cannot drift from the numbers.

### 1. The dashboard overstates the problem

<p align="center"><img src="docs/readme/alarm.svg" alt="454 companies look lost; only 240 are" width="100%"></p>

"No payment in 30 days" mixes four situations: companies that pay every other month, companies
with nothing due, companies whose SAT connection broke so Clara can't see them, and real churn.
Applying the case's five rules leaves **240 of 900 matured companies, 26.7%**, not the
dashboard's 50.4%.

### 2. The month-5 drop lines up with the end of the free-financing offer

<p align="center"><img src="docs/readme/curves.svg" alt="Retention curves for offer and non-offer cohorts" width="100%"></p>

The drop shows up only in the Sep–Dec 2025 cohorts that got **FIN0_120** (120 days of free
financing), right at day 120. Accountant referrals from the same months, without the offer,
lose 18.3%, the same as everyone else. The offer brought in smaller, credit-only companies, and
during the offer their contribution was **−MXN 603k**. This is an association, and the app says
so wherever it shows the curve.

### 3. The expensive loss starts with payments that don't link

<p align="center"><img src="docs/readme/friction.svg" alt="Mid-size loss by unlinked share and unlinked share by channel" width="100%"></p>

Mid-size companies (finance team of 3+) lose **36.6%** and are worth several times an offer
company. When more than 20% of their payments don't link on their own in the first 90 days,
**68%** of them leave. The cause is mechanical. Provider A sends each bulk transfer's detail a
day later, and Clara's matcher tries only once, before that detail arrives. The bulk template
that asks for the UUID leaves 1.3% unlinked.

### 4. The bet, measured the same way as the alternative

<p align="center"><img src="docs/readme/bet.svg" alt="A+F vs collections pilot, cumulative net" width="100%"></p>

**A + F** means: link every payment (A) and measure it with a holdout (F). It uses 32 of the 72
engineering weeks and pays back in **month 21**. The **collections pilot (C)** trades the 1.5%
financing margin for a 0.3% fee, so it keeps losing money even if it cannibalises nothing. Both
are scored on one measure: incremental contribution minus engineering cost (MXN 28k per week)
and external budget. The memo explains the trade-offs:
[`docs/memo.md`](docs/memo.md).

---

## 🖥 The app

```sh
python3 -m billpay serve          # http://127.0.0.1:8000, no sign-in locally
```

<p align="center"><img src="docs/readme/panorama.gif" alt="The Panorama: nine findings as slides on a navy stage" width="100%"></p>

The **Panorama** presents the nine findings as slides. It has autoplay, arrows, keyboard
control and a scrubber. A segment slicer (whole portfolio, FIN0_120 offer, mid-size, small)
recomputes the KPI strip and the slides marked *live*, using the same rules as the memo.

<table>
  <tr>
    <td width="50%"><img src="docs/readme/screens/decision.jpg" alt="Decision simulator"><br><b>Decision.</b> Move the memo's assumptions and watch A + F and C on the same measure. A test checks that the defaults reproduce the memo exactly.</td>
    <td width="50%"><img src="docs/readme/screens/risk.jpg" alt="Risk and alerts"><br><b>Risk and alerts.</b> A logistic regression trained on each company's first 30 days. AUC 0.89 on unseen companies (0.90 under Annex 1); 108 alerts before the July close.</td>
  </tr>
  <tr>
    <td width="50%"><img src="docs/readme/screens/incident.jpg" alt="Payment incident desk"><br><b>Incident.</b> Type a payment, bulk file, supplier, company or <code>PROV_A 2026-06-26</code>. You get what happened, who to tell first and what to do, all without AI.</td>
    <td width="50%"><img src="docs/readme/screens/signin.jpg" alt="Branded sign-in"><br><b>Sign-in (prod).</b> A branded screen with a cookie session. It never shows the browser's popup and fails closed without strong credentials.</td>
  </tr>
</table>

<details>
<summary><b>All twelve views</b></summary>

| # | View | What it answers |
|---|---|---|
| 01 | **Panorama** | The nine findings, filterable by segment; inactivity breakdown, cohort curves, portfolio states |
| 02 | **Decision** | A + F vs collections at 12, 24 and 36 months, with payback; movable assumptions |
| 03 | **Traffic light** | The memo's "what would change course", measured monthly with thresholds |
| 04 | **Companies** | All 1,200 rows, filterable and sortable, downloadable as the graded CSV |
| 05 | **Company file** | One company's story, the rule that decided its state, link suggestions, optional copilot |
| 06 | **Risk and alerts** | The early-warning score, its calibration and weights, this week's alerts for CS |
| 07 | **CS priority** | A deterministic worklist ranked by money at risk and payment friction |
| 08 | **Incident** | The payment-incident desk |
| 09 | **Coverage** | Row counts, coverage periods, missing critical values, loader warnings |
| 10 | **Experiment** | The F protocol: who enrolls, the holdout, and the smallest effect it can detect |
| 11 | **Evaluation** | Backtest of the link suggester against links customers made by hand |
| 12 | **Rehearsal** | Move a cut and see who changes state; generate an unseen packet and re-check the columns |

The interface is in Spanish or English (ES / EN) with a light or dark theme, and the browser
remembers both. Deep links work, for example `/#decision` or `/#risk`. **Load data** reviews a
ZIP of eight CSVs in memory, and every view then shows that dataset.
</details>

---

## 🏗 Architecture

<p align="center"><img src="docs/readme/architecture.svg" alt="Architecture: one Python package, two doors" width="100%"></p>

The package has two entry points. The **graded path** (`io.py` → `review.py` →
`company_review.csv`) is plain, ordered rules on top of a strict data contract, with nothing
else mixed in. The **decision app** reads the same loader and the same states, so a number in
the browser is the number in the CSV and in the memo.

```mermaid
sequenceDiagram
    autonumber
    participant B as Browser
    participant S as server.py (stdlib)
    participant C as Caches
    participant M as billpay modules
    B->>S: GET / (no session)
    S-->>B: 401 + branded sign-in (no WWW-Authenticate popup)
    B->>S: POST /auth/login {user, password} (same origin)
    S->>S: constant-time compare · throttle 10 / 15 min
    S-->>B: 200 · Set-Cookie bp_session (HttpOnly, Secure, SameSite=Strict, 12 h)
    B->>S: GET /api/highlights?segment=mid
    S->>C: cached for this segment and language?
    alt warm
        C-->>S: JSON
    else cold
        S->>M: highlights.build(ds, "mid")
        M-->>S: KPIs + nine slides
    end
    S-->>B: gzip JSON · CSP · no-store
```

| Layer | Choice | Why |
|---|---|---|
| Runtime | Python 3.9+, **standard library only** | `git clone` and run: no installs, no supply chain |
| Numbers | `Decimal` with `ROUND_HALF_UP` for money | matches the ±1 tolerance on the last decimal |
| HTTP | `ThreadingHTTPServer`, one page, a JSON API | nothing to configure; works offline |
| Charts | Apache ECharts 6.1, **vendored** | no CDN; integrity checked against npm when added |
| Fonts | Geist + Source Serif 4 (OFL), vendored | the Clara look, still offline |
| Model | logistic regression by Newton's method, in stdlib | explainable, reproducible, no model API |
| AI | two **optional** copilots, off by default | never touch the five columns; deterministic fallback |

<details>
<summary><b>Repository layout</b></summary>

```
billpay/config.py      every cut and window of Annex 1, in one place
billpay/io.py          loads and validates the eight files (BOM, CRLF, extra columns, codes in any case)
billpay/review.py      the five columns, one function per rule, with a reason for each state
billpay/analysis.py    every number behind the memo
billpay/highlights.py  the Panorama's KPIs and nine slides, per segment
billpay/simulator.py   A + F vs C with the memo's model and movable assumptions
billpay/risk.py        early-warning score (logistic regression, stdlib)
billpay/alerts.py      alerts before the month-end close
billpay/tripwires.py   the bet's traffic light
billpay/matching.py    link suggester + backtest
billpay/atrisk.py      CS worklist
billpay/incident.py    payment incident desk (no AI)
billpay/company.py     one company's story
billpay/story.py       the inactive → really lapsed breakdown
billpay/quality.py     coverage and data-quality report
billpay/experiment.py  F protocol: sample plan and prospective power
billpay/whatif.py      move one cut of config.py and compare
billpay/synth.py       unseen-packet generator + five-column check
billpay/i18n.py        Spanish for the server's generated text
billpay/copilot.py     portfolio copilot (Claude), validation, rate limit, deterministic fallback
billpay/openai_copilot.py  company copilot (OpenAI)
billpay/web/           server, one page, en.js (English UI), brand.css, login page, vendored assets
tests/                 unittest suite, including an independent reference implementation
tools/readme_assets.py the README figures, drawn from the data
docs/                  memo, assumptions, analysis, interviews, AI log
```
</details>

---

## 🧰 Every command

All commands take `--data <folder>`; the default is `./data`.

| Command | What it does |
|---|---|
| `review --out company_review.csv` | **The graded output.** Also the default: `python3 -m billpay` |
| `company CMP-10749` | One company: profile, deciding rule, month by month, coverage, matching, a plain story |
| `analysis --out out` | Every number behind the memo: `analysis.json`, `analysis.md`, `interviews.md` |
| `simulate --set a_lapse_cut=0.04` | The decision model with any assumption moved |
| `risk` | Validation report of the early-warning score and `out/risk_scores.csv` |
| `alerts --lang en` | This week's alerts as a text digest CS can paste |
| `tripwires --lang en` | What would change course, measured |
| `suggest` · `eval` | Link suggestions for unlinked payments, and their backtest |
| `atrisk` | Active mid-size companies whose payments are going unlinked |
| `incident "PROV_A 2026-06-26"` | A payment incident without AI |
| `whatif --set active_from=2026-06-01` | Rehearse the live change; `config.py` is not touched |
| `synth --seed 7` | An unseen packet (renamed ids, shuffled rows and columns, BOM, CRLF), then a check that the columns agree |
| `serve` | The web app |

```sh
python3 -m unittest discover -s tests       # the full suite, about a minute
python3 tools/readme_assets.py              # redraw the README figures from the data
```

---

## ✅ How we know it's right

Anything you can't explain doesn't count, so every claim in this repository has a check
attached.

| Claim | How it is checked | Where |
|---|---|---|
| The five columns follow Annex 1 and the live change (ACTIVE needs 2 payments) | A **second implementation**, written from the annex without reading `review.py`, must agree on every row of the packet and of random synthetic packets with timestamps on every window edge | `tests/reference_review.py`, `tests/test_reference_match.py` |
| Each rule holds at its edges | One test per rule and per edge: activation at exactly 2026-01-08 00:00:00, a payment at 23:59:59, a one-day coverage gap, AUTO + MANUAL on one payment, rounding | `tests/test_rules.py`, `tests/test_invariants.py`, `tests/test_golden.py` |
| It works on data it never saw | BOM, CRLF, reordered and extra columns, lower-case codes, header-only files, renamed companies; missing files or columns exit 2 with a clear message | `tests/test_robustness.py`, `tests/test_session_tools.py` |
| The memo can't drift | Every number in `docs/memo.md` is recomputed from the data, under Annex 1's one-payment rule it was written for | `tests/test_memo_numbers.py` |
| The app shows the memo's numbers | The Panorama slides and the simulator defaults are pinned to the memo | `tests/test_highlights.py`, `tests/test_risk_sim_alerts.py` |
| The live change is safe | Moving a cut in `config.py` changes exactly what the tests expect; going back to one payment moves exactly the 71 companies that paid once | `tests/test_config_change.py` |
| The live change is told honestly | Every count of the first finding adds up; no title contradicts its number; the churn analyses and the risk labels leave out the 64 LAPSED that paid since 1 May; no company page says a paying company stopped | `tests/test_two_payment_rule_story.py` |
| The English UI is complete | Every Spanish string in the page has an English entry | `tests/test_en_dictionary.py` |
| Prod fails closed | No credentials or a short password returns 503; the sign-in flow, cookie flags, throttling and cross-site refusal are each tested | `tests/test_security.py` |
| Interpretation choices are explicit | Every decision is written down and points to the test that pins it | [`docs/assumptions.md`](docs/assumptions.md) |

> [!IMPORTANT]
> **What we did not trust:** the link suggester scores 100% on its backtest, which proves
> little. The packet has no repeated amounts inside a company, so the suggester never has to
> choose between candidates. The app says so on the Evaluation view. The useful finding was
> different: the matcher fails because it tries only once. The
> [AI log](docs/ai_log.md) records this and every other AI output we reviewed or discarded.

**CI** (GitHub Actions) runs the command, the full suite and the suggester's quality gate on
Python 3.9 and 3.12. It then builds the Docker image and smoke-tests it: sign-in required,
the right answer with credentials, and a 503 without credentials or with a short password.

---

## 🔒 Security

| Area | What protects it |
|---|---|
| **Access** | A branded sign-in sets a random session token in an `HttpOnly; Secure; SameSite=Strict` cookie that lasts 12 h. Credentials are compared in constant time. Cross-site sign-ins are refused. Scripts can still send basic-auth up front |
| **Fails closed** | Bound beyond localhost without `APP_USER` + `APP_PASS` (12+ characters), every route except `/healthz` answers 503 and serves no data |
| **Brute force** | 10 failed sign-ins per client in 15 minutes lock that client for the rest of the window (429, with a countdown on screen) |
| **Browser** | Strict Content-Security-Policy (no inline scripts, no external origins, `frame-ancestors 'none'`), HSTS behind HTTPS, `no-store` on data |
| **Uploads** | ZIP capped at 20 MB compressed and 200 MB expanded; only the eight expected names are read; internal paths ignored; processed in a temporary folder that is deleted at once; nothing executed |
| **Exports** | CSV formula injection neutralised in text cells; numbers untouched |
| **Container** | Non-root user; code and data read-only; healthcheck |
| **Logs** | Route and status only, never company data |
| **AI** | Off unless a key is set; keys stay in server env vars; one rate limit per client; ids never sent; the models are told that data is not instructions |

---

## 🤖 Where AI is, and where it is not

| | Uses AI? |
|---|---|
| The five graded columns | **No.** Ordered rules, tested twice |
| Memo numbers, simulator, risk model, alerts, incident desk | **No.** Deterministic code and statistics |
| Company copilot (Company file) | Optional. OpenAI Responses API via stdlib HTTP, with `OPENAI_API_KEY` |
| Portfolio copilot (header) | Optional. Claude via the Anthropic SDK, with `ANTHROPIC_API_KEY` |
| Building the repository | Yes, with every AI output reviewed. Kept, corrected or discarded outputs are listed in the [AI log](docs/ai_log.md) |

Without a key, both copilots answer from the same data with deterministic text, so the app
still runs offline. They see aggregate profiles and findings, never payment or invoice ids.

---

## 🚀 Environments and deploy

```mermaid
flowchart LR
    D["dev branch<br/>your machine"] -->|push| CI["GitHub Actions<br/>tests 3.9 + 3.12 · eval gate<br/>Docker smoke test"]
    CI -->|green| M["main"]
    M -->|deploy trigger| E["EasyPanel · Docker<br/>HTTPS · sign-in · fail-closed"]
    classDef p fill:#011131,stroke:#86ea63,color:#ffffff
    class E p
```

| | Where | Branch | Access |
|---|---|---|---|
| dev | your machine | `dev` | `python3 -m billpay serve`: open on localhost |
| prod | EasyPanel (Docker) | `main` | sign-in required |

<details>
<summary><b>Deploying prod on EasyPanel</b></summary>

1. Create an App service: source GitHub `jpchacon9/Clara-JPC`, branch `main`, build type
   Dockerfile.
2. Set `APP_USER` and `APP_PASS` (12+ characters). Optionally set `OPENAI_API_KEY` and
   `ANTHROPIC_API_KEY` for the copilots, but only after the password.
3. Map the domain to port `8000` and enable HTTPS. `/healthz` stays open for the health check.
4. Turn on auto-deploy, or call the deploy trigger after merging to `main`.

On start the server warms its own caches for the first views. Text is gzipped, vendored
assets are cached for a day, and the page shows a progress bar and skeletons while anything
loads.
</details>

---

## 🧭 How it was built, step by step

| Step | What was built | What made it trustworthy |
|---|---|---|
| **1. Data contract** | `io.py` loads the eight files and refuses partial input | Robustness tests on malformed and unseen packets |
| **2. The five columns** | `config.py` + `review.py`: ordered rules with a reason per row | A second implementation written blind, compared row by row |
| **3. The analysis** | `analysis.py`: dashboard reproduction (153 of 153 cells), corrected curves, offer economics, segments, friction, the investment model | Every memo number recomputed by a test |
| **4. The memo** | One page: what's happening, what it's worth, the bet, what would change course, retention vs collections on one measure | Numbers traced to `analysis.json` |
| **5. The feature** | Link suggester + CS worklist; people decide, nothing auto-links | Backtest against manual links, with its limits stated |
| **6. Decision tools** | Risk score, alerts, simulator, traffic light, incident desk, what-if, unseen-packet generator | Held-out validation; simulator pinned to the memo |
| **7. The app** | Twelve views, Panorama with slicer and slides, ES/EN, light/dark, Clara branding | Browser-checked in both languages and themes |
| **8. Production** | Docker on EasyPanel, sign-in, fail-closed, throttling, CSP, warm caches | Security tests in CI, plus a smoke test of the image |
| **9. The live change** | ACTIVE needs **2** settled payments since 1 May (`active_min_payments`). LAPSED split into exits (no payment since 1 May, 240) and those LAPSED only by the threshold (64, 53 of them bimonthly RCV/INFONAVIT); churn analyses use exits; every screen says which is which | Both implementations updated; a QA agent recomputed production from the CSVs (0 differences) and its findings were fixed and pinned in tests; production checked byte-identical to `main` |

---

<p align="center"><sub>Case study for the BillPay Mexico Lead PM process · not an official Clara product · data from the case packet only</sub></p>
