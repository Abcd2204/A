# Market data and eligibility

**NO VALIDATED EDGE.** Only the offline generator, parser fixtures, calendar, local storage and mocked network paths have been tested here. A single Apple bar from the [Alpaca FAQ](https://docs.alpaca.markets/docs/market-data-faq) exercises the format used on 2023-09-29. It cannot support an investment inference. Authenticated REST, live streaming, the completeness of corporate actions, actual account limits and independent history remain unverified.

## Reproducible data workflows

Run from the repository root after installing the pinned environment. Inputs use inclusive session dates. The first command is entirely offline.

```sh
python -m data.ingestion --source synthetic --symbols SPY QQQ --start 2020-01-02 --end 2024-12-31 --seed 42 --output var/demo.parquet
python -m data.ingestion --source csv --input var/licensed.csv --symbols SPY QQQ --start 2020-01-02 --end 2024-12-31 --output var/import.parquet
python -m data.ingestion --source alpaca --symbols SPY QQQ --start 2020-01-02 --end 2024-12-31 --cache var/cache --output var/iex.parquet
python -c "from data.storage import liquidity; print(liquidity('var/iex.parquet'))"
```

For Alpaca, first verify network reachability and permissions locally. A credential-free request to the data host may give an HTTP error from the origin. A proxy denial, TLS failure or DNS failure blocks use. Never disable TLS verification or work around restrictions. Only when authorized, supply a paper account's `ALPACA_PAPER_KEY` and `ALPACA_PAPER_SECRET` via the process environment. The reader uses a fixed HTTPS host, refuses redirects, and has no order API. Use a single downloader per account and a single writer per path. Each History instance paces calls to at most 150/minute, observes server cooldowns and bounds transport retries and pagination. Break large tick requests into short windows.

Each successful monthly symbol slice is cached for restart. Rerun the same command after interruption. Extending the requested interval reuses identical windows and refreshes incomplete boundaries. Actions are refreshed on each run. To check revisions or repair incomplete files, use a fresh cache directory and output name. Store paths may point to a persistent mounted drive. Keep each Parquet file together with its adjacent `.parquet.json` SHA-256 manifest. A mismatch or missing file blocks loading. Preserve both, plus the input rights, retrieval details, original data snapshot, configuration and Git revision for each experiment. Manifest integrity checks detect accidents but cannot establish authenticity. Use trusted files only. Never redistribute data without permission.

## Data contract and exclusions

- `data.storage.load_daily(path)` verifies the manifest and revalidates the panel. Source tags distinguish `synthetic`, `csv` (coverage unknown) and `alpaca-iex`. Generated prices use Gaussian log shocks, fixed starting levels, approximate OHLC ranges, simulated volumes and no corporate actions. Keep them out of all economic evidence, even if exported to CSV.
- Licensed CSV requires the header `date,symbol,open,high,low,close,volume,dividend,split`. Supply raw USD prices, share volume, cash distributions in USD per post-action share on the ex-date (zero otherwise), and new shares per old share (one otherwise). Use ISO calendar dates, e.g. `2024-03-11`. A daily date is an exchange session label, never an indication of publication at midnight. Consume daily OHLCV only after the completed session and vendor delay. A vendor's aggregated daily open and close need not equal primary listing auction prints.
- Daily ingestion deduplicates exact rows and rejects conflicting duplicates, non-finite prices, invalid OHLC ranges, zero volume, missing symbols, holidays, gaps and adjusted close-to-close moves over 25% in magnitude. The latter require independent review. Do not remove affected dates to force acceptance. A complete rectangular panel can exclude IPOs, delistings, halts or thin issues. Treat this as selection bias.
- Calendars use pinned exchange-calendars XNYS sessions for 1990–2040 with early closes and DST. Check exchange notices for extraordinary closures. For hourly and tick data retain explicit UTC timestamps. Use `data.validation.last_completed(now, lag_minutes)` with an offset-aware clock for the expected daily label and `fresh(timestamp, now, max_seconds)` for event age. Confirm arrival timestamps separately. Clock skew or vendor delays can otherwise introduce leakage.
- Alpaca bars use raw adjustment and disable ticker remapping. Historical identity changes such as FB to META require an independently reviewed point-in-time identifier map. [Corporate actions](https://docs.alpaca.markets/reference/corporateactions-1) are requested with all quality levels to make incomplete records visible. They are queried by process date with a 120-day buffer on either side of the requested interval and joined by ex-date. Cash dividends and forward or reverse splits are supported. Unknown ex-dates and other actions in the interval trigger review. Feed omissions, restatements, process lags beyond the buffer and currencies absent from responses can invalidate accounting. The module does not verify payment timing or tax. To supply a separately audited action ledger add `--actions var/actions.csv` to the Alpaca command. Give one row per affected symbol and date using `date,symbol,dividend,split`. Empty dates imply no event. Confirm no unresolved special events before use. Never combine adjusted prices with separate actions.

## Coverage and latency

The [Alpaca Basic plan](https://docs.alpaca.markets/docs/about-market-data-api) documentation lists stocks and ETFs, 30 streaming symbols, 200 historical calls/minute, history since 2016 and a 15-minute restriction on recent historical data. Entitlements can change. This implementation selects IEX explicitly. **IEX is one venue.** Its prints, size, volume, quote imbalance and spread do not measure the entire market. US consolidated SIP, including delayed SIP where entitled, is outside this adapter. Real-time IEX messages can be delayed by the network and historical bars can be revised.

The synchronous `History.records` generator supports [bars](https://docs.alpaca.markets/reference/stockbars) at 1Min, 5Min, 15Min, 1Hour and 1Day, [quotes](https://docs.alpaca.markets/us/reference/stockquotes-1) and [trades](https://docs.alpaca.markets/us/reference/stocktrades-1). The interval is half-open. Results follow vendor symbol ordering. Sort by event and arrival time before replay. One-sided quotes invalidate the previous market and emit gap markers. Raw quote sizes retain vendor units. Verify round-lot conventions and trade condition codes before using them for execution or order flow.

```python
from data.providers.alpaca import History
from data.validation import intraday

client = History("var/cache")
bars = client.records(["SPY"], "2024-03-11T13:30Z", "2024-03-11T20:00Z", interval="5Min")
valid, gaps = intraday(bars, ["SPY"], "2024-03-11", "2024-03-11", minutes=5)
print(len(valid), len(gaps))
```

The intraday auditor covers regular-session 1, 5 or 15 minute windows only. The daily engine does not use hourly or tick records. `data.providers.stream.stream(["SPY"])` is an async iterator for [IEX quotes and trades](https://docs.alpaca.markets/docs/real-time-stock-pricing-data). It retries transient disconnects with exponential delay and emits gap events. Stop consuming signals after gaps or corrections until the history is reconciled. The stream does not reconstruct missed ticks, queue priority or order-book depth.

## Universe and other sources

The initial candidates SPY, QQQ, IWM, DIA, AAPL, MSFT, NVDA, AMZN, GOOGL, META, XLF, XLK, XLE, XLV, TLT and GLD are a convenience list of recognizable instruments. Historical liquidity has **not** been established. DuckDB's `liquidity` report computes first and last observations, session counts and median and 10th percentile close-times-volume by symbol. Compute eligibility from trailing data available at each decision. Full-sample statistics are descriptive only. Require independently documented point-in-time membership including delistings before generalizing results. Fixed lists of today's survivors introduce survivorship bias.

Other documentation inspected for potential future adapters follows.

- [yfinance](https://ranaroussi.github.io/yfinance/) states Yahoo data is intended for personal use. No Yahoo downloader is enabled. Check current vendor terms and permitted uses before sourcing research data.
- [FRED and ALFRED](https://fred.stlouisfed.org/docs/api/fred/realtime_period.html) support economic vintages. Use actual release timestamps, vintage-specific values and series-specific rights. Current revised values leak future information.
- [SEC EDGAR](https://www.sec.gov/edgar/sec-api-documentation) publishes submissions and XBRL company facts. Observe [fair access](https://www.sec.gov/os/accessing-edgar-data), identify the application and retain accession IDs, actual acceptance times, units and amendments. The reporting period end is insufficient to establish availability. No unverified fundamentals or macro series enter daily ingestion.
