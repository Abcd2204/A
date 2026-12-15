# Local paper operations

This interface is for a dedicated, initially flat, USD Alpaca **paper** account. No externally authenticated call or paper fill has been verified during development. Automated tests substitute a local venue and HTTP responses. There is no live or prop-firm execution route.

## Setup and supervision

Use a local machine with a persistent disk, synchronized clock and controlled access. Review the [risk policy](../RISK_POLICY.md). Verify account ownership, automation permission, applicable terms and data entitlements first. Ensure all starting cash is settled, no orders exist, and no other app or operator will trade the account. Use a single writer for trading decisions.

Start at the repository root. Without `--paper`, commands only inspect the local snapshot or persist a local stop.

```sh
python -m execution status
```

For authorized testing only, inject `ALPACA_PAPER_KEY` and `ALPACA_PAPER_SECRET` through the operating system's secret manager into the paper process. The CLI reads the process environment. Set `QF_MODE=paper` and `QF_AUTHORIZE_PAPER=yes` in that process. Never store credentials in Git or provide them to the dashboard. In separate supervised terminals use the same local journal, by default `var/paper.sqlite`.

```sh
python -m execution --paper status
python -m execution --paper watch
```

The watcher reconciles approximately every ten seconds plus network time. It can submit cancellations and cannot initiate new trades. Monitor its JSON output with an external heartbeat alarm. If the process stops, broker orders may still be active. A second authorized CLI invocation may request a paper trade. Each invocation below is a separate action with potential paper side effects. Do not run them as a batch.

| Purpose | Invocation |
|---|---|
| Evaluate a fixed SMA(60) baseline and request at most one paper order | `python -m execution --paper rebalance --data var/iex.parquet` |
| Request a specific supervised paper order | `python -m execution --paper order --intent-id KEY --symbol SYMBOL --shares SIGNED_INTEGER` |
| Cancel a tracked order using its returned client ID | `python -m execution --paper cancel --client-id CLIENT_ID` |
| Latch a local stop, including without credentials | `python -m execution stop` |
| Latch, request cancellation and reconcile with the paper broker | `python -m execution --paper stop` |

Use `--db PATH` consistently if overriding the journal. The dashboard stop uses the default path, so keep the default when supervising through the dashboard. The local stop must be picked up by an authorized process. SQLite serializes journal access with network operations. Requests may wait behind an in-flight call. Verify stop and order state directly at the broker if process health is uncertain.

The daily bridge requires a checked Alpaca IEX dataset from `python -m data.ingestion --source alpaca`, at least 61 sessions through exactly the previous XNYS session and reviewed corporate actions. Synthetic, arbitrary CSV, incomplete and future panels are refused. Review the selected universe and data before every invocation. The fixed baseline uses the same `strategies.signals` function as replay with daily rebalancing. It converts weights at prior closes and observed equity to whole shares, processes reductions first and uses one deterministic intent per day and symbol. Reconcile each paper order before requesting another. This protocol can leave the portfolio far from targets. It never promotes a research winner.

## Execution and recovery

Only approved US symbols, whole shares and ordinary session day limits at observed IEX bid or ask are supported. One outstanding order at a time prevents overlapping opposite orders. Signed quantities express requested changes. Risk may reduce or reject an order. A limit can remain unfilled. Future or stale quotes, abnormal spreads, disabled assets, broker blocks, short positions and additional working orders fail closed. Broker buying power is capped by locally available cash. The ledger holds sale proceeds until the close of the estimated settlement session, using the later observed fill date if polling missed a fill and excluding exchange and US federal holidays. Confirm actual availability separately.

Each distinct intent needs a stable unique key of 1–64 ASCII letters, digits, hyphens or underscores. A hash of the key becomes the broker client ID. A reservation is committed before a single submission attempt. The adapter uses Alpaca-py order request models and bounded HTTP calls to fixed paper and market data URLs with redirects disabled. An acknowledged order starts unreconciled. Run `status` with `--paper` to refresh. A terminal rejection reported by the venue remains in the ledger. HTTP failures, timeouts, rate limits, malformed reports and unavailable lookups leave status unresolved. Never blindly resend or substitute a new key. A crash before transmission can require manual review indefinitely.

Reconciliation compares cumulative fills, positions, open client IDs, the account fingerprint and cash within two cents. Non-atomic broker snapshots can trigger transient mismatches. A later successful check may clear suspension. External cash flows, fees, corporate actions and manual trades can cause persistent discrepancies. Escalate them to the operator and preserve evidence. Back up the journal via SQLite's backup API or copy it after a clean shutdown. Test restore in an isolated offline directory. A restored journal may predate orders or a stop. Verify all activity against the broker before any recovery. Never infer a flat account from an accepted cancellation or stale snapshot.

## Official references reviewed during implementation

- [Alpaca paper trading](https://docs.alpaca.markets/docs/paper-trading) describes IEX-only entitlements and simulated execution limitations including missing market impact, queue position, regulatory fees and dividends. IEX coverage is partial. Model costs independently.
- [Orders](https://docs.alpaca.markets/docs/orders-at-alpaca), [account checks](https://docs.alpaca.markets/us/docs/working-with-account) and [trading protections](https://docs.alpaca.markets/docs/user-protection) describe client IDs, lifecycle, buying power and restricted trading.
- [Alpaca intraday margin rule](https://docs.alpaca.markets/us/docs/the-intraday-margin-rule) describes changes from legacy PDT rules. Confirm the account's actual restrictions directly. This implementation disallows borrowing regardless of the broker's reported multiplier.
- [SEC settlement bulletin](https://www.investor.gov/introduction-investing/general-resources/news-alerts/alerts-bulletins/investor-bulletins/new-t1-settlement-cycle-what-investors-need-know-investor-bulletin) documents standard T+1 for covered transactions from May 28, 2024.
