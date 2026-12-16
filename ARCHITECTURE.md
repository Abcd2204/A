# QuantFlow architecture

The Git root is the QuantFlow project in repository A. Import packages directly from this root. A single checkout avoids a redundant nested directory. Python is locked through pyproject.toml and uv.lock. The terminal has an independent Node lockfile. No runtime service requires Codex.

| Component | Responsibility | Contract |
|---|---|---|
| data/providers and ingestion | Permissioned reads and local inputs | A DailyProvider returns raw bars. IEX quotes and trades are separate UTC events |
| data/validation and storage | XNYS calendar, anomaly checks and provenance | Sorted OHLCV and actions in checksummed Parquet. DuckDB provides liquidity diagnostics |
| features and strategies | Causal signals | Session × symbol close targets. Zero exits. NaN holds |
| portfolio | Constrained strategy allocation | Trailing returns, current holdings, sectors, turnover, buying power and annual risk |
| models | Training, calibration, drift and versioning | Evaluation results only |
| risk | Independent marks and order sizing | Reduces or blocks requested shares |
| backtesting | Events, settlement and portfolio accounting | ReplayResult with daily marks, orders, fills and positions |
| research | Configuration, evaluation, statistics and registry | CLI and HTTP clients share the pipeline |
| prop | Evaluation and funded-account state machines | Net returns and aligned events. No external API |
| execution | Paper adapter and durable OMS | Separate process with scoped credentials, one outstanding order and reconciliation |
| backend, monitoring and frontend | Experiments, display and operator stop | FastAPI serves React and structured event logs. No broker proxy |

## Two control paths

Research starts at research.__main__ or backend.app. Validation precedes feature engineering. The strategy can request weights at a close. Replay schedules a later opening attempt. Independent checks bound quantity and settlement eligibility. Each event updates the ledger and marks risk. Analytical buy-and-hold comparisons are isolated in backtesting.passive. Neither model scores nor allocator diagnostics submit instructions. Replay can combine multiple sleeves in a shared cash account. See [replay contracts](docs/replay.md).

Paper starts through execution.__main__. Alpaca-py validates request models. Fixed REST hosts, distinct secrets, authorization gates and a dedicated paper journal confine broker activity. The supervised SMA bridge reuses signal generation, risk limits and settlement dates. A reservation precedes submission. Uncertainty suspends orders until reconciliation. The dashboard can only latch the local stop. Paper liquidation requires independent manual review. No live or proprietary execution adapter exists.

## Durable state

The research database under QF_HOME defaults to var/research.sqlite. Each fingerprint combines configuration, data, code and lockfile. Data revisions create new trials. A started attempt without completion signals interruption. A retry can create a new attempt while preserving earlier records. The database keeps summary rows, compressed results, holdout boundaries and consumed seals. The dashboard indexes its own runs by manifest. Historical final results never enter this index.

The paper database defaults to var/paper.sqlite independent of QF_HOME. Both processes must see the same local file. External storage is supported via filesystem paths to mounted datasets and model artifacts. Parquet manifests detect corruption. The model evaluator uses atomic replacements and fold digests. SQLite journals require reliable local file locking.

The service targets a trusted single-user machine. A process permits two concurrent study requests. Bounded strategy grids run serially to limit memory. This project supplies no distributed order service, remote identity provider or unattended trading host. Read the [operations guide](docs/operations.md).
