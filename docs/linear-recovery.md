# Does linear regression improve late recovery?

**It reduced losses on comparable dates. It did not establish a profitable strategy.** Ordinary least squares (OLS) took 17 trades and lost $186.50. No variant earned $3,000 in any completed ten-session window. Cash earned $0. **NO VALIDATED EDGE.**

This is a follow-up to the [$50,000 scenario](independent-50k.md). All figures are simulated USD net of modeled trading costs, before firm fees, profit splits and taxes. The two separate six-month accounts started at $50,000 each. Totals are the sums of their P&L. No Lucid Trading product or execution rules were verified.

## Same opportunity set

Both matched policies stay flat until 20 complete prior recovery setups are available. The first nine setups of the July–December 2023 sample occur during that warm-up. Those nine trades earned $458 for the original rule. Removing them explains the difference between the original +$92 and the matched −$366. In January–June 2025 both rules can start scoring immediately.

| Policy at $4 round trip | Jul–Dec 2023 | Jan–Jun 2025 | Combined | Trades | Largest drawdown in either period | Best complete 10 sessions |
|---|---:|---:|---:|---:|---:|---:|
| Original, no warm-up | +$151.50 | −$59.50 | +$92.00 | 34 | $407.50 | $186.00 |
| Unfiltered after warm-up | −$306.50 | −$59.50 | −$366.00 | 25 | $407.50 | $144.50 |
| Historical mean filter | −$306.50 | −$59.50 | −$366.00 | 25 | $407.50 | $144.50 |
| Linear regression | −$272.00 | +$85.50 | −$186.50 | 17 | $373.00 | $144.50 |

The filtered and matched strategies made the same risk checks independently. Regression improved combined P&L by $179.50 compared with the matched rule. A conditional 95% block-bootstrap range for that difference spans roughly **−$114 to +$516**. Zero is inside it. This sample is too small to establish repeatable improvement. The fit was also less accurate than the historical mean on all scored opportunities, measured by root mean squared prediction error in dollars.

| Sample | Scored setups | Historical mean error | OLS error |
|---|---:|---:|---:|
| Jul–Dec 2023 | 11 | $95.70 | $97.38 |
| Jan–Jun 2025 | 17 | $137.18 | $138.66 |

## Stress tests

| Combined P&L | Original | Matched | OLS | OLS improvement vs matched |
|---|---:|---:|---:|---:|
| Base | +$92.00 | −$366.00 | −$186.50 | +$179.50 |
| Double cost | −$44.00 | −$466.00 | −$254.50 | +$211.50 |
| One minute later | −$3.50 | −$225.50 | +$22.00 | +$247.50 |

The small gain in the delayed scenario is a sensitivity result. It provides no basis to select the delay for trading. The recommendation remains cash. On this evidence the programme is not economically viable.

## Method and limitations

1. Use the same one-minute NQ proxy, one micro unit, entry checks, exits, costs and $2,000 continuous trailing limit as the previous study. The model can only skip an existing setup. Session clocks include idle days.
2. At the close labelled 10:59 Eastern, compute returns in basis points from the 09:31 open to the 09:59 close and from the 10:30 close to the 10:59 close. The first possible entry is labelled 11:01.
3. Fit OLS with an intercept, using only earlier complete recovery setups, starting with available January 2023 history. The target is hypothetical base-cost net dollar P&L of one trade for each setup, including skipped signals. Refit before each subsequent forecast, then add that day's realized outcome to the training history after the forecast. Require predicted net profit strictly above zero. This is an exploratory cutoff without any authorization to trade.
4. The 2024 holdout stays closed. The first 2025 prediction therefore uses only 31 observations from 2023. Forecasts include 28 scored setups across both evaluation samples. Some fall outside account limits. Fixed forecasts are reused for cost and delay stress tests. Verify all unfiltered summaries against the archived reference.
5. Draw 5,000 sets of paired daily P&L differences using moving ten-session blocks within each separate period, seed 42. Truncate to the original period lengths and take the 2.5th and 97.5th percentiles of combined differences. This conditions on the fitted forecasts and realized account paths. It cannot capture refit uncertainty, new market regimes, data selection or real fills.

These samples have already been examined. Chronological forecasts limit leakage, but the experiment is exploratory. The dates are not a fresh independent test. NQ and MNQ trade separately. Minute-bar fills and intraday compliance remain unverified. No brokerage credentials, challenge purchase, or account integration are involved.

## Reproduction

Use Python 3.12 from this branch with uv 0.12.23. The final command requires network access to the pinned public dataset.

```sh
uv sync --frozen
uv run --frozen python -m pytest tests/test_linear_recovery.py tests/test_cycles.py -q
uv run --frozen python -m scripts.linear_recovery
```

Compare `var/linear_recovery.json` against [the saved results](../experiments/linear-recovery-v1.json). The [research run](https://github.com/Abcd2204/A/actions/runs/51944348694) checks the original policy against the earlier snapshot before printing any comparisons.
