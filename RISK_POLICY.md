# Independent risk policy

The default allocation is cash. All strategy outputs are requests. Replay and the paper OMS call `risk.RiskEngine` to approve or reduce each request. The paper adapter accepts only explicit, supervised paper activity. Live and proprietary execution have no adapter. The broker credentials belong only in the local paper process. Treat the operator, local code and database as trusted. Never run an untrusted strategy or notebook with access to those credentials.

## Initial research assumptions

| Measure | Default action |
|---|---|
| Planned trade loss | Limit new notional × assumed loss fraction to 0.25% of equity |
| Day / week / month loss | Pause additions at 0.5% / 1.5% / 3% |
| Peak drawdown at least 5% | Halve planned trade loss budget |
| Peak drawdown at least 7% | Pause additions |
| Peak drawdown at least 10% | Latch emergency state and initiate stop procedures |
| Order / symbol / total gross | Cap at 25% / 25% / 95% of equity |
| Order frequency | At most 20 approved requests per rolling minute |
| Paper quote age / spread | Deny above 30 seconds / 30 bps or if invalid |
| Overnight | Allowed for the daily research baseline. `Limits(allow_overnight=False)` blocks overnight entries. It does not schedule liquidation. |
| Unknown status / failed reconciliation | Suspend submissions until a successful broker reconciliation |

`risk.Limits` is immutable and configurable in Python for research. Paper uses fixed defaults. Limits apply to new sizing. Existing holdings may drift above allocation thresholds. Buy size is the minimum of requested shares, available settled funds, remaining position and portfolio budgets, order size and planned loss budget divided by assumed per-share loss. The default 2% planning distance is a sizing assumption. There is no guaranteed stop or resting protective order. Replay may use different baseline constraints for benchmark measurement. Benchmark exemptions are unavailable to the paper interface.

Period losses use the last mark preceding the New York day, ISO week and calendar month, including overnight gaps. At inception the base is initial equity. A period pause can clear on recovery or period reset. Peak drawdown uses the running maximum including inception. Initial loss instead compares current equity with starting capital. The paper journal keeps both, average-cost realized P&L, marked unrealized P&L, open buy risk and settled funds. Only a fresh reconciled snapshot is actionable. Mark timing affects measured drawdown. Sparse sampling and outages can miss temporary breaches.

## Stop and response

1. On a critical fault, issue the authenticated dashboard stop or run `python -m execution stop` against the same local database. Check that the stop latched. A local latch alone cannot reach the broker.
2. Keep the authorized paper watcher running or invoke `python -m execution --paper stop`. It attempts to cancel tracked eligible pending orders and obtains account and position observations. A pause cancels pending buys. An emergency requests cancellations on both sides. Inspect errors and verify all orders independently at the broker. Resolve foreign orders there.
3. Acknowledge that positions can remain open. The paper latch blocks all new submissions, including sells. Any liquidation requires manual action by an authorized operator in the broker's paper interface. Verify fills, positions, cash and outstanding orders before declaring the incident resolved. Manual fills will intentionally break local reconciliation.
4. Preserve logs, snapshots and broker evidence. Investigate before making any recovery decision. The latch has no automated reset. Never delete the ledger, create an alternate order ID, or start another journal to evade a restriction.

Gaps, trading halts, illiquidity, delayed observations, network failures and rejected or unfilled exits can push losses past 10%. Paper supervision is polling based. A stopped process cannot intervene. Rehearse recovery in isolation. See [paper operations](docs/paper.md).

## Evidence before deployment

Require at least three months of forward paper observations, sufficient independent trades, robust out-of-sample evidence, stress tests after realistic costs, reconciliations and stop drills, dependable monitoring and independent review. Profit or elapsed time alone cannot authorize deployment. Separate legal age, account eligibility, permissions, operational security, risk approval and explicit human authorization are all outstanding. No supported configuration enables live execution.
