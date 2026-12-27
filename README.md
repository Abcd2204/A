# QuantFlow V3

**NO VALIDATED EDGE. The programme is not economically viable.**

QuantFlow is a local US equity and ETF research platform with cash-account replay, seven model families, portfolio constraints, independent risk checks and a supervised Alpaca paper adapter. The default terminal uses seeded synthetic prices. No authenticated history, real programme payout or forward paper sample supports deployment. Live trading and external prop account execution are unavailable.

[Verification record](PROGRESS.md) · [Capital and evidence](RESEARCH_METHODOLOGY.md) · [Data rights and coverage](DATA_LIMITATIONS.md) · [Risk policy](RISK_POLICY.md) · [Architecture](ARCHITECTURE.md) · [Roadmap](DEVELOPMENT_PLAN.md)

## Walk-forward entry quality

[中文入場分析](docs/entry-quality-zh-HK.md) · [Frozen design](docs/entry-quality-protocol.md) · [Forecast ledger](experiments/entries-v1.csv) · [Results](experiments/entries-v1.json)

The new logistic meta-label rule retained the $125 maximum planned risk and replaced the 1.25 relative-volume requirement. It lost $769 on 27 entries compared with $951.50 lost on 23 original entries. Prediction errors exceeded the historical win-rate reference in both disjoint periods. Reject this model. Additional Kalman, hidden Markov and GARCH inputs failed the net profitability screen.

Use `python -m scripts.entry_audit` for a standard-library-only check of the archived ledger. After setup, run `uv run --frozen python -m scripts.entry_study` for the full replay with public data access.

## Failed-breakout loss controls

[中文減虧分析](docs/loss-controls-zh-HK.md) · [Frozen protocol](docs/loss-controls-protocol.md) · [Trade comparison](experiments/loss-v1.csv) · [Results](experiments/loss-v1.json)

Halving available risk per trade reduced net losses from $951.50 to $95.50 across two separate half-years. The worse intraday drawdown fell from $1,150.50 to $323.50. Trading fell from 23 entries to ten, with only one entry in the second period. The paired change in net profit remains uncertain. Keep the signal rejected and the account flat.

Run `python -m scripts.loss_subsets` offline for the equal-count diagnostic. After installation, run `uv run --frozen python -m scripts.loss_study` to replay all controls with the public historical source. These research options leave all trading defaults unchanged.

## First-break signal audit

[中文訊號解析](docs/breakout-zh-HK.md) · [Frozen protocol](docs/breakout-protocol.md) · [Daily decisions](experiments/breakout-v1.csv) · [All results](experiments/breakout-v1.json)

The five-minute breakout and relative-volume rule lost $951.50 after costs across two disjoint half-years. Zero of 24 complete ten-session windows qualified. Reject it. The daily record explains both the 23 hypothetical trades and the 225 days without trades.

Use `python -m scripts.signal_viewer` at the repository root, then open `var/signals.html` locally. This uses the standard library and the archived decisions. After installing the research dependencies, run `uv run --frozen python -m scripts.breakout_study --explain 2023-07-20` to inspect a single day, or omit `--explain 2023-07-20` for a complete replay using the public data source.

## Opening pressure and ten-session feasibility

[中文回測及可達性分析](docs/opening-pressure-zh-HK.md) · [Frozen protocol](docs/opening-pressure-protocol.md) · [Results](experiments/opening-pressure-v1.json) · [Trade ledger](experiments/opening-pressure-v1.csv)

The early-strength, late-entry rule lost $1,305 across two disjoint half-years on a public NQ proxy. Even choosing the best of the six entry times or cash with hindsight, while retaining the standard stops, modeled costs and $125 sizing budget, the best complete ten-session upper bounds were $2,762 and $2,086. No long-only signal restricted to those same rules could have delivered $3,000 in those windows. The bound is diagnostic only. The target is unverified under other conditions.

After setup, run `uv run --frozen python -m scripts.opening_pressure_study` with public source access. A separate implementation checks all 300 net bounds before the script writes the results. No account authorization or order submission is involved.

## Multi-contract MNQ and VWAP study

[中文回測報告](docs/mnq-vwap-zh-HK.md) · [Historical and bootstrap results](experiments/mnq-vwap-v1.json) · [Trade ledger](experiments/mnq-vwap-v1.csv) · [Diagnostics](experiments/mnq-vwap-review-v1.json) · [Original research plan](docs/phase1/README.md)

The volume-confirmed long entry lost $396 with risk-based sizing and $339 with one contract across two separate half-years. Zero of 24 complete ten-session windows reached $3,000. Reject the signal. The account simulation uses NQ minute data and hypothetical MNQ fills. The $125 risk ceiling permits up to five whole contracts under the base assumptions. Account-qualified sizing returns zero without verified capacity. No external execution is enabled.

After setup, run `uv run --frozen python -m scripts.vwap_study` with network access for the pinned public data. The full report and ledger are written under `var/`. The experiment excludes 2024. The earlier one-contract studies and equity account limits remain available unchanged.

## Regime and trade selection study

[中文回測報告](docs/regime-study-zh-HK.md) · [Results](experiments/regime-v1.json) · [Simulated trades](experiments/regime-v1-trades.csv)

The independent research module combines monthly Markov state estimates, trend and reversal selection, Ridge, GARCH and resampled risk checks. It lost $238 over the two disjoint samples. No qualifying $3,000 cycles were observed. After setup, run `uv run --frozen python -m scripts.regime_study` from the repository root. This requires public data access and writes the complete study under `var/`. The standard dashboard and broker adapters remain separate.

## Independent $50,000 research screen

[The six-month report](docs/independent-50k.md) tests $3,000 in ten sessions with a strict $2,000 trailing drawdown. All six rules failed. It uses a research-only NQ price proxy and one micro unit. No Lucid Trading plan is implied. [Review the saved windows](experiments/independent-50k-v1.json) or run `uv run --frozen python -m scripts.cycle_study` on this research branch after installation. It downloads a pinned public file and never contacts a broker.

## Start locally

Use a clean checkout on a workstation or dedicated server. Install Git, CPython 3.12, Node.js 24 with npm and [uv](https://docs.astral.sh/uv/). A first install needs network access to PyPI and npm. After setup the demo and tests work offline. Run commands from the repository root. On Windows use x64 Python and install the Microsoft Visual C++ runtime required by XGBoost.

```sh
git clone --branch qf/mnq-entry-quality https://github.com/Abcd2204/A.git QuantFlow
cd QuantFlow
python -m pip install uv==0.12.23
```

Linux

```sh
./scripts/setup.sh
. .venv/bin/activate
```

Windows PowerShell

```powershell
.\scripts\setup.ps1
.\.venv\Scripts\Activate.ps1
```

Alternatively run the setup steps individually. Without shell activation, prefix Python commands with `uv run --frozen`.

```sh
uv sync --frozen
npm --prefix frontend ci
npm --prefix frontend run build
uv run --frozen python -m pytest -q
```

Start the dashboard and open [localhost on port 3000](http://127.0.0.1:3000/).

```sh
python -m uvicorn backend.app:app --host 127.0.0.1 --port 3000 --no-access-log
```

The **Research Lab** runs and saves experiments. Open **Analytics** to compare similar periods. **Profitability** calculates target returns and runs a hypothetical prop evaluation with 500 paths. **Risk** distinguishes a simulated drawdown from the separate local paper stop. **Monitor** shows replay events. A flat curve after a drawdown pause can mean the system stayed in cash. Read the [terminal guide](frontend/README.md).

## Reproduce research

Copy [config/default.json](config/default.json) to a new JSON file to change approved symbols, strategy, dates, HKD capital, one-way cost, lookback, execution delay or regime filter. Pass it via `--config`. The default example uses seven instruments, 2020–2024, seed 42 and HKD 30,000. The explicit file below is optional. With no file the CLI generates the same fixture in memory.

```sh
python -m data.ingestion --source synthetic --symbols SPY QQQ IWM DIA XLF TLT GLD --start 2020-01-01 --end 2024-12-31 --output var/demo.parquet
python -m research backtest --data var/demo.parquet
python -m research compare
python -m research robust
python -m research pairs --pair SPY QQQ
python -m research train --model ridge --objective net
python -m research train --model logistic --objective probability
python -m research prop --rules config/prop/hypothetical-v1.json
python -m research scenarios
python -m research history
python -m scripts.evidence
```

The last command regenerates [the synthetic snapshot](experiments/synthetic.json) including seven model evaluations. Detailed local JSON reports and the SQLite registry are in `var/`. Retrieve a saved full report with `python -m research report --id RUN_ID`. Rerun interrupted commands unchanged to reuse validated downloads, model folds and completed trials. See [hypotheses and ML](docs/alpha.md), [execution assumptions](docs/replay.md) and [programme rules](docs/prop.md). The simulator also accepts an independent after-cost series with aligned trading events through `python -m prop --input var/oos.csv`.

## Authorized historical research

First confirm permission, source coverage and the [data contract](DATA_LIMITATIONS.md). Use either licensed raw CSV or Alpaca IEX. For Alpaca only, supply paper data credentials through a local secret manager after the credential-free connectivity check. Environment variables are documented in [.env.example](.env.example). No file is automatically loaded. Never send credentials through chat, browser, logs or Git.

```sh
python -m scripts.connectivity
python -m data.ingestion --source alpaca --symbols SPY QQQ IWM DIA XLF TLT GLD --start 2020-01-01 --end 2024-12-31 --output var/iex.parquet
python -m data.ingestion --source csv --input var/licensed.csv --symbols SPY QQQ IWM DIA XLF TLT GLD --start 2020-01-01 --end 2024-12-31 --output var/import.parquet
```

Use just the applicable ingestion command. For the IEX path, continue as follows. Substitute the CSV output when appropriate.

```sh
python -c "from data.storage import liquidity; print(liquidity('var/iex.parquet'))"
python -m research backtest --data var/iex.parquet
python -m research compare --data var/iex.parquet
python -m research robust --data var/iex.parquet
python -m research train --data var/iex.parquet
python -m research prop --data var/iex.parquet
```

For the local dashboard, set `QF_PANEL` to the validated Parquet path and optionally `QF_CONFIG` to matching JSON **before** starting the server. The dashboard needs no network access or broker credentials. It locks the configured period and plots just the validation interval. Use at least 300 sessions and include SPY for the benchmark. The operator chooses the file. The browser can only select symbols present in it. Keep private datasets on a trusted single-user loopback service. Local history is separated by panel manifest. No web route opens the final holdout.

Only after an independently reviewed strategy specification is fixed should a researcher seal the dataset and then perform a single final evaluation. A changed fingerprint or second attempt is refused. These commands apply to fixed rules. ML is evaluated on development folds only.

```sh
python -m research freeze --config config/default.json --data var/iex.parquet
python -m research holdout --config config/default.json --data var/iex.parquet
```

## Docker

Use a current BuildKit-enabled Docker installation. The image runs as an unprivileged user. The named volume retains local research state. The published port binds only to loopback.

```sh
docker build -t quantflow:v3 .
docker run --rm -p 127.0.0.1:3000:3000 -v quantflow-state:/app/var quantflow:v3
docker run --rm --network none quantflow:v3 python -m research robust
```

For a managed HTTPS proxy use a trusted CA bundle with `docker build --secret id=proxy_ca,src=/etc/ssl/certs/ca-certificates.crt -t quantflow:v3 .`. No TLS bypass is required. Do not pass trading credentials into the web container.

## Paper supervision and safety

`python -m execution status` reads only the local journal. For a separately authorized dedicated paper account, read [paper operations](docs/paper.md), run `python -m scripts.connectivity --paper`, then provide the paper-only keys, `QF_MODE=paper` and `QF_AUTHORIZE_PAPER=yes` solely to the paper process. Start with `python -m execution --paper status` and `python -m execution --paper watch`. The watcher reconciles orders and enforces cancellations. A separately invoked rebalance can request at most one paper order. The demo never launches it.

`python -m execution stop` latches the default local paper journal. The web control also requires an operator-supplied random `QF_STOP_TOKEN` of at least 32 characters. The watcher must see the same `var/paper.sqlite`. Verify cancellations and open positions at the broker. **A stop cannot confirm liquidation.** There is no automatic reset. See [incident response](RISK_POLICY.md) and [recovery](docs/operations.md). Use Codex Cloud for development and tests only.

## Test

```sh
python -m pytest -q
ruff check .
npm --prefix frontend test
npm --prefix frontend run build
```

Optional browser tests use a running synthetic server, a separate Python environment with `playwright==1.62.0` and Chromium installed via `python -m playwright install chromium` or the executable path in `QF_CHROMIUM`. Run `python scripts/browser_check.py` and `python frontend/tests/prop_browser.py`. Tests never require real broker credentials. GitHub Actions checks Linux and Windows. See [PROGRESS.md](PROGRESS.md) for actual execution results.
