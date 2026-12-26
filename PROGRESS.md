# Verification and research record

**NO VALIDATED EDGE. The programme is not economically viable.**

The initial GitHub checkout was empty. Work was integrated from independent qf/data, qf/replay, qf/alpha, qf/execution, qf/prop and qf/ui branches. The local test record covers the software gates only. No licensed multi-year historical panel, broker credentials, challenge or paper account was provided or accessed. No order, purchase, registration or live activation occurred.

## Phase results

| Phase | Changed areas and checks | Findings, failures and remaining work |
|---|---|---|
| 1 | AGENTS.md, pyproject.toml, uv.lock, .gitignore, data, tests/test_data.py. One foundation test passed. Dependency compatibility check passed | Reproducible synthetic generator. Do not infer actual returns |
| 2 | data/providers, ingestion, validation, storage, DATA_LIMITATIONS.md, tests/test_data*. 17 tests passed including a published AAPL IEX sample through mocked transport | Fixed empty outlier handling and incomplete pagination. Ingestion CLI wrote and reloaded 8,806 synthetic bars for seven symbols. REST entitlement, WebSocket behavior, historical liquidity, point-in-time membership and action completeness remain unverified |
| 3 | backtesting, docs/replay.md, tests/test_replay.py. 23 tests passed | Tested settlement, splits, dividends, invalid fills, delay, cash and gap risk. Daily prices cannot reconstruct intraday extremes or queue position |
| 4 | strategies, features, research, experiments/synthetic.json, RESEARCH_METHODOLOGY.md. Ran backtest, compare, pairs, robust, scenarios, history and a one-use synthetic freeze/holdout exercise | Validation rejected momentum. No real holdout opened. Historical evidence remains unavailable |
| 5 | models, features, docs/alpha.md. All seven model families evaluated. Combined strategy, ML and portfolio suite passed 29 tests | A short early smoke sample underperformed its mean baselines. In the full default fixture only boosting and ensemble reduced forecast loss. Neither result establishes tradable value. No activated model |
| 6 | risk, portfolio, RISK_POLICY.md and execution tests. 26 combined risk and OMS tests passed. Six allocation methods compared | Thresholds are assumptions. A 10% limit can be breached. Reconcile and review manually before taking any action |
| 7 | backend, monitoring, frontend, tests/test_api.py and browser scripts. Three API and three frontend tests passed. Production build passed. Chromium checked six tabs at 1440 and 390 pixels and prop output at 1366 and 380 pixels | Large lazy-loaded Plotly chunk triggers a build warning. npm reported zero production vulnerabilities. Single-user local interface, no remote security assessment. Paper data is inspected via CLI |
| 8 | execution, docs/paper.md, .env.example. Mock HTTP, ambiguous submission, duplicate intent, partial fill, rejection, cancellation, restart and second-process stop tests passed | Broker authentication and three months of forward observations outstanding. A durable stop requires watcher cancellation and independent position checks. Operator handles any liquidation |
| 9 | Dockerfile, setup scripts, GitHub Actions, scripts/journal.py, docs/operations.md. Docker image built and replay plus prop decision ran with networking disabled. Isolated restore test passed | First container build lacked the Cloud proxy CA. A temporary trusted bundle fixed it. Disk exhaustion interrupted a model trial and a later rebuild. Fold/trial resume and fewer image layers recovered both. Windows and external CI success require independent verification |
| Prop | prop, config/prop, docs/prop.md, frontend simulator and tests/test_prop.py. 18 tests passed | Corrected minimum-day counting to use actual fills. Official Trade The Pool MAX Swing terms only partially verified. Product page returned 403. Firm probabilities remain unavailable. No account integration |

## Local checks

Python 3.12 on Linux, Node 24, two CPU cores and approximately 8 GiB of memory. The final offline suite returned **125 passed**. Starlette's test client and the broker SDK produced two upstream deprecation warnings concerning AnyIO and legacy WebSockets. Ruff passed. npm tests returned **3 passed**. The browser exercises created isolated synthetic runs. Credential-free HEAD checks reached both Alpaca hosts and returned HTTP 404 at their roots. This confirms transport only. Authentication and feed permissions remain untested.

The server test, browser walkthrough, synthetic dataset import, protected holdout, optimizer, model folds and container ran separately. The installed package graph passed uv pip check. The cloud session restarted during development. The working tree, lockfiles, registry and experiment report survived. The code fingerprint in the saved snapshot matched the current research implementation.

## Negative results retained

The [snapshot](experiments/synthetic.json) contains synthetic outcomes only. Seed 42, 1,258 sessions, HKD 30,000 converted at the planning rate, 10 bps adverse execution per side and one-session delay. Dates describe the fixture calendar.

- The full demo lost 4.39% in USD after execution costs and ended in cash under the drawdown pause. The chart's long flat segment records inactivity.
- The separate July 2022 through December 2023 validation slice started flat after warmup. All eight invested alternatives lost money. Cash returned zero in USD. Momentum lost 8.25%, lost 8.97% at doubled costs and reached 10.14% observed drawdown. Volatility-matched excess was −3.69 percentage points. The annualized mean bootstrap interval ran from −17.14% to +4.80%. All ten preliminary checks failed. Only 40 of 70 overfitting partitions had adequate variation, so the probability estimate is withheld.
- The hypothetical 500-path programme simulation gave a 2.2% pass frequency, 99.4% termination frequency including post-pass termination, and 1.2% payout frequency. Mean net cash flow was approximately −HKD 1,359 over 252 sessions after fees and FX. These diagnostics are **not estimates for a real firm**. Actual pass, termination, payout, income and drawdown probabilities are unknown.
- Even in the smooth arithmetic scenarios, only HKD 50,000 at 30% annual net reaches the lowest recurring income objective. It fails that objective on first-month liquidation. Do not relax exposure limits to chase the difference.

Production remains blocked pending [the outstanding gates](DEVELOPMENT_PLAN.md). Preserve unsuccessful trials and obtain independent evidence before reconsidering any candidate.

## Independent USD 50,000 cycle study

**NO VALIDATED EDGE.** [Findings and reproduction](docs/independent-50k.md) · [All trials](experiments/independent-50k-v1.json) · [Repeat replay](https://github.com/Abcd2204/A/actions/runs/51940530479)

| Gate | Result | Limits and follow-up |
|---|---|---|
| Data | Added the pinned public file check in scripts/futures_catalog.py. The [first replay](https://github.com/Abcd2204/A/actions/runs/51939900793) stopped at 104 missing minutes over two days. scripts/cycle_study.py then excluded all eight affected periods. Five complete six-month periods remain, two disjoint. | NQ bars serve as a price proxy for one micro unit. The provider's roll handling, timestamps, MNQ fills and intraminute drawdown paths are unverified. No 2024 prices used for research. |
| Rules and simulation | Added config/prop/independent-50k-v1.json, prop/cycles.py and prop/micro_proxy.py. A fixed-dollar intraday peak carries across non-overlapping windows. Entry limits use prior equity. Costs, delayed entry and permanent freezes are tracked. | Independent hypothetical research only. No Lucid product or account rules verified. No execution interface. |
| Research | [First batch](https://github.com/Abcd2204/A/actions/runs/51940045856) rejected three entries. [Second batch](https://github.com/Abcd2204/A/actions/runs/51940242542) added three alternatives and latency stress. All six failed, even before firm fees. Zero successful cycles in either primary sample for any rule. A separate repeat matched all 19 variants including cash. | Late recovery netted $92 combined, then −$44 at double costs and −$3.50 with delayed entry. Two disjoint samples and reused exploratory data cannot establish a probability of payout. The programme is not economically viable on this evidence. |
| Verification | Added tests/test_cycles.py and .github/workflows/research-inputs.yml. Sixteen targeted tests passed. [Linux and Windows](https://github.com/Abcd2204/A/actions/runs/51940242530) each passed Ruff, 141 Python tests, the synthetic robustness command, three frontend tests and the build. | GitHub Actions provided execution because the selected Cloud machine was unavailable. Prior Python deprecation warnings persist. npm install reported one critical and one low advisory across the existing dashboard dependency tree. Production reachability is unverified. Triage before deployment. Dashboard dependencies unchanged. |

Do not raise exposure, activate a funded account or buy an evaluation from these results. Preserve the failed trials and keep the final holdout sealed.

### Portfolio regression found during final verification

A [later repeat](https://github.com/Abcd2204/A/actions/runs/51940705184) of the unchanged numerical code failed in the existing sleeve-constraint test on Linux. The risk-parity optimizer reported failure on a diagonal covariance matrix with equal variances. Its initial inverse-volatility estimate already gives the exact optimum in that case. `portfolio/__init__.py` now returns normalized inverse volatility for diagonal covariance and supplies the analytic gradient to the solver for correlated assets. The constraint projection, failure checks and risk limits are unchanged. `tests/test_risk_parity.py` checks equal risk contributions for equal variance, unequal diagonal and correlated matrices. The one-contract research replay never calls this optimizer.

## Linear regression on late recovery

[Report](docs/linear-recovery.md) · [Saved results](experiments/linear-recovery-v1.json) · [Replay](https://github.com/Abcd2204/A/actions/runs/51944348694) · [Verification](https://github.com/Abcd2204/A/actions/runs/51944348609)

- Added `scripts/linear_recovery.py`, `tests/test_linear_recovery.py` and a read-only comparison workflow. The Cloud executor was unavailable. GitHub Actions ran the analysis, 20 targeted tests, and all 148 Python tests on both Linux and Windows. Ruff, the synthetic robustness command, three frontend tests and the build passed. The existing npm dependency warnings remain unresolved.
- Replayed both prior disjoint samples with identical size and risk limits. The unfiltered summaries matched all six archived period and stress combinations. OLS lost $186.50 versus a matched $366 loss after the same warm-up. The conditional paired range crossed zero. OLS lost $254.50 with doubled fees and slippage. The $22 result with later entry is insufficient to select that timing. All strategies failed the cycle target.
- **NO VALIDATED EDGE.** Only 28 scored setups. The samples were previously examined, 2024 was excluded and 2025 began with stale training history. Actual MNQ fills and firm eligibility remain unverified. No trading integration changed. Keep cash pending independent evidence.

## Monthly regime and trade selection study

**NO VALIDATED EDGE.** [中文報告](docs/regime-study-zh-HK.md) · [All summaries](experiments/regime-v1.json) · [Simulated fill audit](experiments/regime-v1-trades.csv)

- Added `prop/regime_models.py`, `prop/regime_risk.py`, `prop/regime_engine.py`, `scripts/regime_study.py`, `tests/test_regime.py` and `.github/workflows/regime-study.yml`. The Cloud machine was unavailable. Read-only GitHub Actions jobs executed the study on the independent research branch. There is no broker connection.
- Fixed candidate definitions and six hourly decision times before scoring. Use monthly expanding fits with one prior session embargo, a three-state Markov transition estimate, block-resampled Ridge, variance-targeted GARCH and a separate stress veto. Simulate the first eligible daytime order, at most one micro-sized long trade daily, with the existing portfolio risk limits. All 15 previous recovery control summaries match the archive. No 2024 prices were used.
- The [preliminary run](https://github.com/Abcd2204/A/actions/runs/51950821058) was superseded. Its GARCH horizon included the skipped minute, and its doubled-cost policy comparison used a base-cost control. Corrected both and added regression tests. [Corrected study](https://github.com/Abcd2204/A/actions/runs/51950916863) and [repeat with fill audit](https://github.com/Abcd2204/A/actions/runs/51951290469) matched exactly across 15 monthly fits, 34 historical trials over five cohorts and 13 resampled variants across two disjoint periods. The full replay uses 5,000 paths per variant and period. Historical fits stay frozen while risk is recomputed on each path.
- The full rule made 31 simulated trades, all momentum, 11 winners and 20 losers. Net P&L was +$73.50 in July–December 2023 and −$311.50 in January–June 2025. Zero of 24 complete ten-session windows met the target. Double costs lost $362 combined. One-minute latency made $48 combined. Do not select the delay after the fact. The complete rule lost $330 more than the original recovery setup. No policy achieved a $3,000 cycle on any tested cohort.
- [Verification](https://github.com/Abcd2204/A/actions/runs/51951290495) passed Ruff, 164 Python tests, synthetic robustness, three frontend tests and production builds on Linux and Windows. 36 targeted tests passed in the separate replay job. Two dependency deprecation warnings and the existing npm advisories (one low, one critical) remain unresolved. Do not deploy.
- The NQ proxy, stale 2023 training data at the start of 2025, prior inspection of evaluation periods and unverified Lucid Trading terms prevent forward, execution or payout claims. Obtain eligible instrument-level quotes, actual terms and genuinely unseen evidence before reconsidering any rule. Keep the holdout sealed. No purchases, credentials or external execution were involved.

## Phase 1 of the next $50K study

[Research plan](docs/phase1/README.md) · [36 methods](docs/phase1/models.md) · [References](docs/phase1/references.md) · [Future validation and independent review](docs/phase1/validation.md)

- Documentation only. This phase uses the earlier regime research commit 261f7df. No new strategy, data collection, execution change or new performance claim.
- Reconciled the two primary periods against the existing 31-row trade audit. Net wins total $1,125 and net losses total $1,363. The sample lost $238 after modeled costs and $114 before them at unchanged fills. Zero of 24 complete ten-session windows qualified. The previous strategy stays rejected.
- The user permits futures leverage in the independent research scenario, capped at one MNQ contract. Account funding, permissions and Lucid terms remain unverified. Do not apply the historical 95% notional rule to the proposed primary simulation or treat hypothetical fills as funded-account eligibility. Keep separate controls for the legacy assumptions. Maintain the equity cash-account policy and disable all external prop execution.
- Next proposed hypothesis compares reclaiming a causal daytime VWAP proxy with and without time-matched relative-volume confirmation. Retain news days and report them separately. Preserve 2024 and reserve a genuinely new forward period under a zero subscription budget. No new assessment of today's market or real fills is available.
- Phase gate covers literature and methods, constraints, arithmetic and research design. New strategy tests, credible real-time data access, blind evaluation and financial viability remain outstanding. **NO VALIDATED EDGE.**
