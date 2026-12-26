# Can a $50,000 account complete eight to ten cycles in six months?

**NO VALIDATED EDGE. Reject all six trading rules for this target.** Each produced zero successful cycles in both primary periods, and none succeeded in the three additional overlapping periods. The best full 10-session result was $496.50, or 16.55% of the target. Even the highest realized gain partway through any window was only $738. The largest simulated drawdown at base cost was $1,398. Neither the observed drawdowns nor the protective stops guarantee a loss limit.

This [scenario](../config/prop/independent-50k-v1.json) uses the requested dollar rules. No specific Lucid Trading product or stage was selected. The $50,000 is nominal. The opening loss allowance is $2,000. No account was opened, no order was sent, and no fee was paid. The programme is not economically viable **on this evidence**. Payouts, fees, eligibility, consistency rules and automation permissions for a particular plan remain unverified.

## What improved

Waiting for a rebound until 11:01 produced the strongest combined result in the two disjoint samples. Across 34 trades it grossed $228. At $4 per trade that left $92. At $8 it lost $44. A one-minute delay at $4 also erased the gain. This is an exploratory comparison of six rules after examining results. The small gain fails the cost test and the second period lost money. Stay in cash.

All figures below are simulated USD. The two primary samples are July–December 2023 (126 sessions) and January–June 2025 (122 sessions), each started separately at $50,000. Each has 12 complete attempts plus a partial window. Net P&L and drawdown include partial windows. The last two columns use all five periods at base cost.

| Rule | Trades in primary samples | Jul–Dec 2023 | Jan–Jun 2025 | Best 10 sessions | Worst drawdown |
|---|---:|---:|---:|---:|---:|
| Cash | 0 / 0 | $0.00 | $0.00 | $0.00 | $0.00 |
| Opening breakout | 24 / 9 | −$611.50 | −$296.00 | $247.50 | $1,017.50 |
| Failed breakdown | 7 / 5 | −$512.50 | −$393.00 | $0.00 | $607.00 |
| Filtered breakout | 16 / 4 | −$116.50 | −$163.00 | $221.50 | $736.00 |
| Timed entry | 43 / 47 | −$1,302.00 | −$90.50 | $496.50 | $1,398.00 |
| Selloff reversal | 10 / 1 | −$647.00 | −$117.00 | $231.00 | $1,059.00 |
| Late recovery | 20 / 14 | $151.50 | −$59.50 | $238.00 | $407.50 |

### Stress tests

The first three columns sum P&L from two separate six-month runs. This is a comparison of dollars across observations. It is not a continuous annual return. The replay recalculates eligibility, stops, position risk and subsequent trades in each trial. Doubling costs or delaying entry can change the number of trades.

| Rule | Base | Double costs | Entry one minute later | Resampled six-month P&L, 5th / 50th / 95th percentiles |
|---|---:|---:|---:|---:|
| Cash | $0 | $0 | $0 | — |
| Opening breakout | −$907.50 | −$1,039.50 | −$834.00 | −$880.00 / $81.00 / $1,064.00 |
| Failed breakdown | −$905.50 | −$953.50 | −$687.00 | −$797.50 / −$423.00 / −$140.50 |
| Filtered breakout | −$279.50 | −$359.50 | −$375.50 | −$605.50 / $77.00 / $836.00 |
| Timed entry | −$1,392.50 | −$2,285.00 | −$1,519.50 | −$1,299.00 / −$663.50 / $1,057.00 |
| Selloff reversal | −$764.00 | −$808.00 | −$561.00 | −$834.50 / −$299.00 / $285.00 |
| Late recovery | $92.00 | −$44.00 | −$3.50 | −$391.50 / $136.50 / $672.50 |

Each active rule had **zero cycles in 1,000 resampled six-month paths**. None of these paths breached the drawdown limit or triggered the permanent freeze. For each rule, start a fresh random generator with seed 42. Sample overlapping ten-session blocks of whole trading days with replacement from the eligible May–December 2023 and January–July 2025 spans. Each block stays within one span. Concatenate and truncate to the 126-session calendar of the first primary sample. Reapply risk limits in order. Percentiles condition on surviving the period and use the lower order statistic. Blocks reuse observations, omit unseen shocks and mix market regimes. These are descriptive stress outcomes. A zero count does not imply zero future probability. No payout probability can be inferred.

## Why more tuning of these entries cannot reach the target here

A diagnostic uses hindsight to allow one long micro position per session, free trading, no risk limits and perfect exit selection. Each day, take the maximum positive difference between a subsequent high and an eligible entry price, multiply by $2 and add those daily amounts within each fixed window. Include the entry bar high and the exit bar high even though the simulation exits at the last bar open. An alternative bound allows entry at **any** prior low, including the same minute as the high. Both deliberately overstate what trading could capture. Neither value enters a signal or a fill.

| Start of six months | Sessions | Full windows | Windows possibly reaching $3,000 with any entry | With the four tested entry times |
|---|---:|---:|---:|---:|
| 2023-05 | 128 | 12 | 8 | 1 |
| 2023-06 | 127 | 12 | 6 | 1 |
| 2023-07 | 126 | 12 | 5 | 1 |
| 2025-01 | 122 | 12 | 12 | 5 |
| 2025-02 | 124 | 12 | 11 | 5 |

Even with the best daily choice among 10:01, 10:02, 11:01 and 11:02, the ceiling is **five windows out of twelve** in the most favorable period. This rules out eight wins in these samples under the tested one-trade, one-micro design. It does not apply to other instruments, schedules or future markets. The periods beginning in adjacent months share data. Only the two primary samples are disjoint.

## How the screen works

- **Cycle accounting.** Start each six-calendar-month period flat. Group consecutive US equity sessions into fixed blocks of ten, including idle sessions. Stop new trades when realized net profit reaches $3,000 within a block. Credit at most one success upon completion. Surplus never buys another win. Equity and the high-water mark persist. A partial block can still breach the limit. No withdrawals, resets or new capital.
- **Drawdown.** Start the peak at $50,000 and include open gains marked net of assumed round-trip cost. Check prior peak against the current session low and check ordered peak-to-trough drops within each trade. A drop of $2,000 or more terminates the run and invalidates six-month success. In a breach, accounting retains the simulated trade endpoint for diagnosis. It cannot estimate a forced liquidation price. No historical variant breached or froze.
- **Risk.** One long trade at most per day. Planned loss including costs is at most 0.25% of the lesser of equity and $50,000, initially $125. Halve that fraction from $1,000 of drawdown. At $1,800 of closing drawdown lock the flat account for the rest of the period. Skip new trades after 1.5% losses from the ISO week opening balance or 3% from month open until the relevant period rolls. No second attempt even after a small loss. Gaps and slippage can exceed planned loss.
- **Price model.** Use the NQ minute series as a proxy with an assumed micro multiplier of $2 per point and a 0.25-point tick. At base, charge $2 round-trip fees plus two adverse ticks on each side, $4 total. Double both inputs for the $8 test. The pre-set entry cap is 95% of prior settled equity divided by the multiplier and rounded down to a tick. Only an opening price strictly through that cap after entry friction can fill. This filters entry notional. Actual futures involve margin and leverage. No futures trading has been enabled.
- **Exit.** The initial stop is half the observed high-low range, rounded down to a tick with a 10-point minimum. When a completed minute closes at least two stop widths above entry and 15 bars are available, raise the stop to the trailing 15-bar low if higher, effective next bar. For a gap through the stop use the opening price. Otherwise model the stop price plus adverse costs. Count the high before the low for ambiguous intrabar drawdown. Exit any remaining position at the open of the bar labelled 15 minutes before the equity session close.

### Signals and chronology

First observe the bars labelled 09:31 through 09:59 Eastern. The opening reference is the first open. The early high and low come from the first 14 bars. Enter at the open labelled 10:01 unless stated otherwise. Skip the intervening bar and delay one additional minute in the latency test.

1. **Opening breakout** tests continuation when the last close exceeds the early high.
2. **Failed breakdown** tests temporary selling when price undercuts the early low during the rest of the observation period and closes above the opening reference.
3. **Filtered breakout** additionally requires a positive first 14 bars, a net rise of at least 55% of the range and a range no wider than 0.8% of the opening reference.
4. **Timed entry** attempts every session subject to the same risk checks, measuring what the signal adds.
5. **Selloff reversal** buys after the early segment closes down, the last close breaks the early low and the decline from the open covers at least 55% of the range.
6. **Late recovery** requires an opening decline and a 10:59 close above both the initial range midpoint and the 10:30 close. Enter at 11:01 and use 10:31–10:59 for stop width.

The first three signals were screened together. The remaining three were added after seeing that batch. The same exploratory samples were reused. No parameters were learned and no unused test sample was opened to choose a winner. Neither the positive results nor the resampling constitute independent out-of-sample validation. Do not advance any rule to forward trading. New evidence would require a genuinely different predeclared hypothesis, authorized contract-specific prices and quotes with known rolls, separate unseen observations and verified programme rules. Keep the same risk budget.

## Data checks and limitations

[Public NQ one-minute file](https://www.kaggle.com/datasets/tgtanalytics/nq-futures-1min-bar-2022-2025), version 1. The host identified the dataset as CC0. The downloader checks connectivity, metadata, version, file size and SHA-256. Consult the provider before redistribution. The repository contains only aggregated results. No continuous-contract adjustment, timestamp convention or venue coverage has been independently certified.

An equity-session calendar defines a common daytime sample with Eastern time and early closes. It is not a futures or prop firm calendar. The runner checks unique minutes, finite positive prices and volume, OHLC geometry and coverage over the requested daytime interval. It skips 2024 during price analysis. Across 478 scheduled sessions in 2023 and January–November 2025, two were incomplete. April 5, 2023 lacked 102 bars and August 29, 2025 lacked two. An initial replay stopped on this condition. The revised study excludes every six-month period touching either gap, removing eight of thirteen. No bars were interpolated or silently counted as idle.

NQ and MNQ have separate order books. Minute bars do not supply actual queue position, bid/ask, trade sequence, exchange outages or execution timing. This price proxy cannot establish tradable fills, intraday compliance, payout economics or firm approval. The existing equity strategies and the hypothetical programme simulator are separate.

## Reproduction

From a checkout of [the research branch](https://github.com/Abcd2204/A/tree/qf/prop-50k-research) with CPython 3.12 and uv 0.12.23, run the following from the repository root.

```sh
uv sync --frozen
uv run --frozen python -m pytest tests/test_cycles.py -q
uv run --frozen python -m scripts.cycle_study
```

Within this command sequence, only the study needs data-host access after setup. It writes `var/cycles.json`. Compare it to [the saved snapshot](../experiments/independent-50k-v1.json) as parsed JSON. The [research workflow](../.github/workflows/research-inputs.yml) checks exact equality. [A second download and replay](https://github.com/Abcd2204/A/actions/runs/51940530479) reproduced the saved results exactly. [Market replay](https://github.com/Abcd2204/A/actions/runs/51940242542) and [cross-platform tests](https://github.com/Abcd2204/A/actions/runs/51940242530) used [the archived implementation](https://github.com/Abcd2204/A/tree/b60f3ef6ee07eb76c6dbb76190863bdffe83787b). The workflow has read-only repository permissions. No account token is needed.
