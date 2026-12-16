# Research methodology and economic screen

**NO VALIDATED EDGE. The programme is not economically viable.** We have no independently validated historical trading edge or evidence of collectible net payouts. The results below are arithmetic or software checks. They cannot establish future probabilities.

## HKD objectives

Use 7.80 HKD per USD, the midpoint of the [HKMA 7.75–7.85 linked band](https://www.hkma.gov.hk/eng/key-functions/money/linked-exchange-rate-system/). This planning constant is independent of market dates. For actual conversion obtain timestamped bank quotes and effective spreads. [FRED DEXHKUS](https://fred.stlouisfed.org/series/DEXHKUS) is a historical reference. The scenario assumes a 25 bp charge each way and no FX changes, taxes, funding costs or interest.

Let C be HKD capital, f = 0.9975, and a be the annual USD return net of trading costs. Invest C × f / 7.80 USD. A smooth effective month earns m = (1+a)^(1/12) − 1. Repatriating that profit gives C × f² × m HKD. The required rate for withdrawal T is T/(C × f²). These are monthly equivalents. Withdrawing profits removes compounding. First-month liquidation also charges conversion on principal, leaving profit C × ((1+m) × f² − 1). The year-end liquidation formula uses a in place of m.

| HKD | USD invested | 5% | 10% | 15% | 20% | 24% | 30% |
|---:|---:|---:|---:|---:|---:|---:|---:|
| 10,000 | 1,278.85 | 41 | 79 | 117 | 152 | 180 | 220 |
| 20,000 | 2,557.69 | 81 | 159 | 233 | 305 | 360 | 440 |
| 30,000 | 3,836.54 | 122 | 238 | 350 | 457 | 540 | 660 |
| 40,000 | 5,115.38 | 162 | 317 | 466 | 609 | 720 | 880 |
| 50,000 | 6,394.23 | 203 | 397 | 583 | 762 | 900 | 1,100 |

The six return columns show monthly HKD profit rounded to whole dollars. Required net monthly USD rates for the income targets follow.

| HKD capital | HKD 1,000 | HKD 3,000 | HKD 5,000 |
|---:|---:|---:|---:|
| 10,000 | 10.05% | 30.15% | 50.25% |
| 20,000 | 5.03% | 15.08% | 25.13% |
| 30,000 | 3.35% | 10.05% | 16.75% |
| 40,000 | 2.51% | 7.54% | 12.56% |
| 50,000 | 2.01% | 6.03% | 10.05% |

Only the 30% scenario with HKD 50,000 reaches the first monthly target. Even there the initial month would yield about HKD 850 on full liquidation. The higher two targets exceed every scenario. None establishes feasibility under a 10% drawdown target. Do not raise leverage, relax limits or condition model selection on these targets.

## Chronology and controls

1. Record the rationale, candidate universe, exclusion rules, calendar, timestamps, data revisions, costs and trial family before collecting results. The initial convenience sample has survivorship bias. Audit liquidity, corporate actions, historical symbol changes and point-in-time availability separately. See [data limitations](DATA_LIMITATIONS.md).
2. Validate the panel. Historical commands reserve the last 20% by session and use the first 80% for development. Fixed rules receive the first 50% as history, start validation flat at 50%, and score through 80%. The synthetic full demo is separate. It deliberately exercises the entire fixture. Minimum study length is 300 sessions.
3. Compare up to nine named strategies including cash, SPY and QQQ, a moving average and an 8% volatility-targeted SPY sleeve subject to risk caps. The latter can miss its target. The matched excess diagnostic compares compounded daily returns scaled down to the smaller realized volatility. It uses ex-post information for measurement only. A zero-volatility path reduces both scaled streams to zero. Portfolio weights are descriptive end-of-validation allocations.
4. Use the [ML protocol](docs/alpha.md) for expanding chronological folds with purging, embargo, train-only transformations, inner parameter choice and calibration. Pair statistics and microstructure features are diagnostics. There is no ML execution path. Validation returns include simulated fills, cash constraints, costs and settlement as detailed in [replay](docs/replay.md).
5. Stress six fixed configurations comprising base, doubled cost, one more session of delay, 75% and 125% lookbacks and the opposite regime setting. Windows are integer and bounded. Regime means use lagged labels. Compute moving-block resamples of already net daily returns with seed 42 and 1,000 paths. Use 10-session blocks and compare 5 and 20. Each path uses consecutive observations within each block and independent block starts. This breaks dependence between blocks and cannot replay a changed order book, risk state or rare unseen shock.
6. Report percentile intervals on annualized arithmetic mean and 252-session compounded outcomes. The first 21 sessions approximate a month. Drawdown probabilities use sampled daily closes. Bootstrap target frequencies scale the same path to each capital level. Re-run replay by capital for lot-size and fee sensitivity. Model output and empirical frequencies are conditional on the observed sample. No credible market probabilities can be supplied until independent data is available.
7. A centered one-sided block test uses Bonferroni correction across at least 15 trials, increased for recorded historical attempts. Preserve failed attempts and report outside searches. Cached results reflect the family count at computation. Reassess multiplicity before any review. The probabilistic Sharpe diagnostic uses daily sample Sharpe, skewness and kurtosis with an independence approximation. The deflated version compares the leading active sleeve with an approximate expected maximum under a zero-mean null using cross-sleeve dispersion. The CSCV overfitting estimate uses 8 contiguous blocks and 70 balanced partitions on fixed development returns. Absent variation invalidates a partition. Omit the estimate when incomplete. Dependence and changing exposures can invalidate these diagnostics.
8. Require positive FX-adjusted performance, Sharpe ≥1, Sortino ≥1.5, profit factor ≥1.3, observed drawdown ≤10%, positive stressed returns, matched excess above zero and adjusted p below .05. Require at least 504 validation sessions, 100 exit fills across at least 52 distinct exit weeks and an identified historical source. These count thresholds are preliminary. Verify independent observations separately. Cash and unavailable ratios cannot pass. Review cannot enable paper or live execution.
9. Freeze fixed rules, exact data, dependencies and code before a single final replay. The local registry protects overlapping periods across symbols and providers. It consumes the seal before computation. Never retry a consumed holdout, replace the registry or repeatedly inspect test dates. This is a workflow safeguard, not protection against a privileged user reading raw data. ML final evaluation remains disabled.

## Metrics and limitations

Account returns use USD equity after entry conversion. Gross equity adds back incurred execution costs on the same fills. Annualization uses 252 sessions, a zero cash yield and zero excess-return hurdle. Sortino divides annualized mean by annualized root mean square downside including zero days. Calmar divides CAGR by maximum observed drawdown. Drawdowns include available opening, post-fill and closing marks. Portfolio gaps can exceed limits. Monthly observations include partial endpoints. Win rate, average gain/loss, profit factor and expectancy use realized disposal fills with average-cost basis. Split fills can count more than once. Turnover sums one-way reference notional divided by opening equity. Costs are USD. Gaps, dividends, FX and withdrawals must be reviewed independently.

The [programme module](docs/prop.md) separates nominal balance, enforceable loss budget and the trader's external money at risk. Hypothetical results cannot validate an actual firm. Unsupported or nonpositive net payouts fail the economic test. No automated account registration, challenge purchase or prop execution exists.
