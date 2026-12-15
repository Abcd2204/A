# Daily US equity replay

`backtesting.replay` is an offline, one-currency cash-account simulator. Supply USD capital after currency conversion. Report currency costs separately from the USD trading ledger. Inputs must be unadjusted daily bars for all XNYS sessions in the interval, including the explicit split ratio and cash dividend per post-split share. Do not combine adjusted prices with corporate action events. Synthetic fixtures test software only.

```python
from backtesting import ExecutionCosts, passive, replay
from data import synthetic

bars = synthetic(["SPY", "QQQ"], "2024-01-02", "2024-12-31")
signals = bars.pivot(index="date", columns="symbol", values="close")
signals[:] = float("nan")
signals.iloc[::21] = [0.10, 0.10]
trial = replay(
    bars, signals, capital=3000, cost_bps=10, latency=1,
    fees=ExecutionCosts(commission_per_share=0.005, sale_fee_bps=0.3),
)
print(trial.daily.tail())
print(trial.orders[:2])
benchmark = passive(bars, "SPY", capital=3000)
```

The example fees illustrate the API. Confirm broker, jurisdiction, trade date and share eligibility before choosing values. Defaults are a 10 bp adverse price adjustment each way and no additional explicit charge. Explicit per-share commissions and sale-side per-share and notional fees supplement the adjustment. To stress explicit charges, scale the `ExecutionCosts` arguments as well as `cost_bps`. No tax, withholding, FX drift, interest, or cash-in-lieu simulation is included.

## Event sequence

1. Apply splits to shares, queued target quantities and pending limit prices before the open. Total basis is unchanged. Credit dividend receivables based on holdings carried into the ex-date. Optional `dividend_pay_date` releases funds on the first session on or after that date. Without it the income counts toward equity and remains unavailable to trade.
2. Release eligible cash and mark opening prices. Check drawdown and period losses, including overnight gaps. Causal target weights originate at prior session closes. A zero exits and a missing target holds. A dictionary of signal frames creates equal-budget sleeves, carrying forward each sleeve's last declared weight when another sleeve rebalances that security. Trades are netted in one account.
3. A close signal freezes target shares as weight × marked equity / close. Reconcile those targets against actual holdings at the open after `latency` sessions, processing reductions first. The open can reduce affordable shares but cannot increase frozen targets. Run independent risk checks for each attempted order, updating cash and exposure sequentially. A 2% planned loss distance is a sizing assumption. No intraday stop execution is inferred.
4. Simulate a price of open × (1 ± cost_bps / 10000). This adverse adjustment combines spread and slippage. Daily bars alone cannot establish a quoted spread. The separate `observed_spread_bps` guard defaults to zero when no quotes exist and accepts a constant stress scenario. Increase `cost_bps` to model the associated price impact. Limit orders require the adversely adjusted opening price to be strictly better than the limit. Neither a touch nor a later intraday price guarantees execution. Use a date-by-symbol `limit_prices` frame indexed by signal dates. Missing limits indicate market orders.
5. Cap shares at `participation` × prior session volume adjusted for splits. The default is 0.1%. This is a capacity proxy, with no knowledge of today's final volume, queue priority, halt duration or opening auction depth. Fill fractions to six decimal places when permitted, or set `fractional=False` to require whole share orders. Small residual holdings after reverse splits can remain untradeable. Partial fills expire after the attempt. Pending amounts represent desired purchases before checks and are neither broker orders nor cash reservations.
6. Mark after fills and at the close. A latched emergency discards open strategy intents and schedules liquidation for the next session open. Only actual simulated fills reduce recorded positions. Partial exits are retried each session while halted. An end-of-sample, halt, gap, illiquid security or spread rejection can leave exposure and losses exceeding the intended limit.

## Cash and reporting conventions

Sale proceeds become available only after settlement. Count days common to XNYS and the US federal business calendar. This conservative approximation can differ from a clearinghouse or broker holiday schedule. Regular-way settlement uses T+3 before 5 September 2017, T+2 through 27 May 2024 and T+1 from 28 May 2024. Restrict studies to the T+3 era or later. Verify exceptions against [FINRA 17-19](https://www.finra.org/rules-guidance/notices/17-19) and [FINRA 24-04](https://www.finra.org/rules-guidance/notices/24-04), both checked during implementation.

- `daily.cash` and `settled` are available USD. `unsettled` includes dividend receivables. Equity adds unsettled funds and marked holdings to available cash. Daily turnover is absolute reference notional divided by opening equity. Exposure is close holdings value divided by equity.
- `realized` cumulates dividends and average-cost sale profit net of fees. `unrealized` subtracts total remaining basis from marked holdings. Net equity equals starting cash plus both P&L components. Gross equity adds back cumulative direct costs on the same fills, with no reinvestment or assumption that the gross path would have sized identically.
- `drawdown` is the close loss fraction from peak marked equity. `worst_drawdown` includes the opening and post-fill marks as well. Intraday extremes between marks remain unknown.
- `average_weights` is the arithmetic mean of close weights for each security held at any point, plus a `Cash` component including unsettled proceeds and dividend receivables. It is neither the latest allocation nor a target.
- `orders` logs attempts including rejected, unfilled and cancelled attempts, with signal date in `asof` and attempted fill date in `date`. `trades` retains only positive fill quantities. Sale `pnl` excludes dividend income. Outstanding positions are marked at the final close without a fictitious terminal sale.
- `passive` is an analytical comparator, isolated from trading. It uses a fully invested policy with cash and settlement constraints, relaxing strategy drawdown, order and concentration limits. A scalar weight makes one initial buy attempt and holds. A dated Series supports causal variable weights. For the same controls as candidate strategies, use `replay` with benchmark signals and identical limits instead.

The simulator cannot establish the timing or feasibility of intraday trades or reconstruct executable consolidated quotes. A viable candidate still needs verified corporate actions, account-specific rules, out-of-sample evidence and forward observation.
