# Research hypotheses and portfolio construction

These routines produce targets and diagnostics only. Research results must pass through replay and independent risk assessment. No ML model, pair diagnostic or regime classifier has paper authorization. Synthetic trials test software behavior only.

## Signal timing and assumptions

Supply a rectangular validated panel of raw bars in ascending US trading-session order. `features.panel` chains daily gross returns as `split × (price + dividend) / prior_price` with dividends per post-split share, separately for opens and closes. This reinvestment convention approximates economic total return for research. Use replay cash accounting for investment performance. Never combine adjusted bars with these corporate actions. Inputs need the universe, corporate actions and fields known on each decision date.

`strategies.signals` reads through close t. Its rows are portfolio fractions, with zero requesting closure and a row of NaNs requesting no rebalance. Send decisions to a subsequent session through replay. Defaults are 60 sessions of history, a five-session rebalance clock anchored to the first input row, and four eligible names. For ranked strategies the best positive scores receive min(20%, 95% / count) each. Missing ranks stay in cash. Ties follow sorted symbol order. Exit at rebalance when eligibility or ranking is lost. Warmup without valid statistics stays in cash. Compare short and medium windows predeclared before running experiments. Charge the configured spread, slippage, commissions and other costs through replay and repeat under doubled costs. High-turnover strategies face particular cost risk.

| Name | Economic hypothesis and rule | Failure modes |
| --- | --- | --- |
| momentum | Slow diffusion of news may sustain winners. Rank L-session returns divided by daily sample volatility over L sessions times √L. Optional sector map subtracts peer mean. Require positive absolute and adjusted momentum. | Reversals, crowded trades and correlated peers |
| reversion | Temporary inventory pressure may unwind. Rank negative rolling close z-scores above 2 in magnitude when below the lower two-sigma Bollinger band, no more than 5% below the 2L-session average, and below same-session VWAP if supplied. | Fundamental breaks, sparse fills, continued declines |
| rotation | Persistent ETF trends may diversify asset exposure. Use momentum × (1 − L-session drawdown) / (1 + positive market correlation clipped at one). Require price above moving average and drawdown ≤10%. Use only the ETF allowlist. | Correlation spikes, delayed rotations and obsolete selections |
| factor | Combine continuation with lower risk and liquidity. Average cross-sectional percentile ranks of momentum, negative volatility, dollar volume and negative absolute market beta over L sessions. Require positive momentum. | Style crashes, unstable betas, scale bias in dollar volume |
| sma | Trend persistence. Above-average closes receive 1 / max(5, active names). | Sideways whipsaws |
| cash, spy, qqq | No-investment return and unconditional single-ETF exposure as opportunity costs. Buy once for the latter two. | Inflation or undiversified market drawdowns |
| passive | SPY target weight min(95%, 8% / annualized trailing volatility). Additional independent controls may limit exposure. Compare realized risk before interpreting excess return. | Volatility spikes or volatility targeting after losses |

The market proxy is SPY when present, otherwise a daily equal-weight panel index. Optional `regime=True` gates rebalance decisions outside cash and single-ETF holds. Risk is permitted only with positive price-to-average trend, 20-session volatility ≤25% annualized, breadth ≥40% above moving average and median dollar activity ≥50% of its rolling median. Unavailable history blocks entry. The optional `features.latent_regimes(panel, train_end)` trains standardized three-cluster K-means on trend, breadth and volatility plus a two-state Gaussian Markov switching variance model on returns. It emits only test cluster IDs and forward-filtered high-volatility probabilities. Similar variances or nonconvergence invalidate the fit. Cluster IDs have no universal ordering. The statistical classifiers remain research diagnostics. Compare rule-based regime switching with the ungated run using `python -m research robust`.

### Optional inputs

* Supply `sectors={symbol: group}` only across periods with known stable historical classifications. Singleton sectors have zero demeaned score. Today's industry taxonomy can introduce leakage.
* For factor models `releases` must contain symbol, UTC-aware available_at, value and quality. Supply higher-is-better numerical scores such as earnings yield and operating profitability computed at publication. Include amendments as new releases. The latest release strictly before New York midnight of each decision date enters the ranks. No filing data or assumed quality is bundled. Exclude stale records explicitly upstream.
* VWAP, spread and imbalance columns are optional. Supply point-in-time end-of-session aggregates only. `features.order_flow(quotes, trades)` expects one symbol and session with timezone-aware timestamp and quote bid, ask, bid_size, ask_size or trade price, size. Each trade uses a strictly preceding quote no older than one second. Size imbalance is (bid size − ask size) / total size. Microprice weights each side by opposite size. Signed volume uses trade-minus-midpoint sign. Rolling diagnostics cover signed flow, trade frequency and square-root summed squared log price changes. Missing quotes leave signs unknown. Partial feeds cannot identify all market pressure. These diagnostics lack queue priority, national quotes and routing latency.
* `python -m research pairs --pair SPY QQQ` checks the last 120 development sessions for return correlation, Engle–Granger cointegration, residual ADF, hedge ratio drift between halves and AR(1) half-life. The spread is log left minus fitted intercept and beta times log right. Half-life is −log(2)/log(phi) for 0 < phi < 1. Residual ADF is descriptive given fitted hedge weights. Cointegration requires multiple-testing adjustment across searched pairs and later stability checks. No pair orders are emitted.

## Machine learning

Run from the checkout with the environment active. These commands use synthetic bars unless a validated dataset is supplied with `--data`.

```sh
python -m research train --model ridge --objective net
python -m research train --model logistic --objective probability
python -m research train --model forest --objective volatility
python -m research train --model boosting --objective downside
python -m research train --model xgboost --objective risk_adjusted
python -m research train --model ensemble --objective net
python -m research train --model linear --objective net
```

Use development data only for direct `models.evaluate` calls. Allow at least 200 complete sessions at defaults. The five-session label compares open t+6 with open t+1, charging proportional entry and exit costs. This simplifies financing, fees and execution. Positive net return gives the binary label. Risk-adjusted labels divide net return by trailing 20-session volatility × √5. Future volatility and downside use annualized RMS of all or negative-only open returns with positive returns replaced by zero for downside.

Daily predictors include trailing returns and ranks, trend, volatility, log dollar liquidity, changes relative to 20-session dollar volume, z-score, market trend, rolling beta and correlation, plus optional VWAP deviation and quote statistics. All instruments on a date share one partition. The second half of usable dates forms three sequential expanding-window tests. Purge horizon + 1 sessions and embargo two more before validation, calibration and each outer test. Inner chronological tuning compares at most two fixed complexity levels. Refit on the first 80% of the outer training window less the gap. Fit a logistic probability map on the separate final 20% for classifiers. Every scaler fits within its estimator pipeline. Forest, boosting, XGBoost and equal-vote ensembles support both classifier and regression tasks.

Positive improvement means lower held-out Brier loss or MSE than a constant training mean. Label overlap prevents interpreting rows as independent trials. Median replacement gives descriptive out-of-sample importance. Drift reports shifts in feature and forecast means in training standard deviations. For net forecasts the fifth percentile calibration residual gives a descriptive lower bound. Its coverage is unverified. The count of positive bounds is a diagnostic only. No model emits an executable instruction. No architecture promotion follows these scores.

Version directories hash transformed data, configuration, code and numerical library versions. Each completed fold atomically stores model and metrics. On restart the evaluator checks the artifact digest and reuses the summary without deserializing executable objects. Restrict write access and never load untrusted joblib files. A changed environment or configuration requires a distinct evaluation.

## Allocation comparison

Use trailing training returns only. The return columns represent strategy sleeves. Supply the current target holdings of each sleeve as a matrix of nonnegative asset fractions. Use actual marked positions and settled buying power on each rebalance.

```python
from portfolio import Limits, compare

weights = compare(trailing_returns, holdings=holdings, sectors=historical_sectors,
                  current=prior_sleeves, actual=marked_asset_weights,
                  limits=Limits(buying_power=settled_cash / equity))
asset_targets = weights.T @ holdings.loc[weights.index]
```

Ledoit–Wolf shrinkage regularizes annual covariance. Compare equal weights, inverse volatility, volatility-scaled equal weights, equal risk contribution via a convex log-barrier objective, constrained mean–variance with clipped and halved annual return estimates and turnover regularization, and inverse volatility discounted by positive correlations. Project each target onto the feasible set. Caps apply to strategy and underlying asset weights, aggregate sector, gross, annualized risk, purchases and absolute turnover. Deficient estimates may justify all cash. Unmapped holdings default to separate instruments in one common sector. When actual weights are omitted, current sleeves are assumed to hold today's mix. This shortcut is appropriate only for static comparisons. Infeasible constraints raise an exception requiring review. Evaluate subsequent returns with replay and actual costs before selecting a method.

## API references

[Calibration](https://scikit-learn.org/stable/modules/calibration.html), [K-means](https://scikit-learn.org/stable/modules/generated/sklearn.cluster.KMeans.html), [XGBoost](https://xgboost.readthedocs.io/en/stable/python/python_api.html), [SLSQP via minimize](https://docs.scipy.org/doc/scipy/reference/generated/scipy.optimize.minimize.html), [cointegration](https://www.statsmodels.org/stable/generated/statsmodels.tsa.stattools.coint.html), [Markov regression](https://www.statsmodels.org/stable/generated/statsmodels.tsa.regime_switching.markov_regression.MarkovRegression.html).
