# MNQ opening pressure test and execution bounds

**Frozen before replay.** Exploratory on previously inspected NQ proxy sessions. No new holdout. No broker connection, no parameter search, no automatic promotion.

## One separate hypothesis

Positive early price pressure may persist as traders complete purchases near the end of the day. Gao, Han, Li and Zhou, [Market intraday momentum](https://doi.org/10.1016/j.jfineco.2018.05.009), Journal of Financial Economics 129 (2018), motivates checking this channel. Our instrument, opening interval, late interval, long-only constraint and stop differ. This is an adaptation. Reversal, intraday news and costs can dominate.

On full US equity sessions only, compare the 09:59 close with the 09:31 open using the existing Eastern minute labels. If positive, enter long at the 15:01 open after a 14:59 sizing decision and one skipped bar. A tie gives no directional entry. Stop width uses the 14:31–14:59 high-low range with the existing half-range tick rounding and ten-point floor. Keep the existing trailing exit and mandatory 15:45 open exit. Early closes stay in the calendar as zero exposure. No new VWAP, trend or volume filter.

## Comparisons and rejection criteria

- $50,000, at most one long order daily, integer sizing at the existing $125 planned risk ceiling, existing daily, weekly, monthly and trailing limits, $4 per round trip per contract. Count fixed ten-session blocks, stop after target until the next block, fail at $2,000 intraday drawdown. Target $3,000 net per block and eight to ten successes per half-year. No intra-period resets. No assumed account eligibility.
- Compare cash, unconditional long at the identical time, the opposite morning sign (also long), the positive rule capped at one, and unknown funding. Stress the positive rule with $8 costs, one more minute, both together, incremental impact and exclusion of provisional event days. Include a retrospective randomized control matched on potential contract count. No replacements chosen on performance.
- Replay every complete cohort in the pinned panel. July–December 2023 and January–June 2025 are the two primary non-overlapping comparisons. Use the same 5,000 paired draws per cohort and 5/10-session moving blocks, with new account paths and fixed original decisions. Compare positive to cash, timed and negative. Report raw 95% and simultaneous Bonferroni intervals for three comparisons using ten-day blocks. Five-day blocks give sensitivity only. Exclude 2024. Never infer validation from previously seen data.
- Reject if either primary sample fails to beat cash net of base or double costs, if the advantage over timed exposure is unsupported, or if the strict risk limit fails. A small sample cannot establish an edge. Judge the frequency target separately. No purchase, new leverage budget or live action follows even a positive result.

## A strategy-independent falsification check

After the simulation, keep the standard exit and stop mechanics, enforce the same unit cost and full $125 per-trade risk budget, but grant perfect foresight to choose the best **one** of the six allowed times each day, or cash. Ignore account depletion, risk cuts, aggregate limits, pending payments and margin for this upper bound only. Sum the best nonnegative daily net values in each complete ten-session window. Count upper bounds of at least $3,000 under standard, doubled, delayed and combined assumptions. Check the single-contract and late-entry subsets separately. Supplement with a gross 15:01 best-exit bound using only pre-exit highs and the exit open, one-lot sign diagnostics on risk-eligible days, and P&L attribution excluding the largest gain and best month.

With linear unit P&L a feasible trade can never earn more than its best legal size times its positive unit P&L. On a losing day, cash dominates. The bound therefore covers every long-only signal constrained to the same slot set, size budget, modeled fills and exit algorithm. It excludes other exits, intraday re-entry and short positions. **It is not a tradable return.** These values cannot enter any decision, feature or fitted model. If this bound fails to reach eight, no signal-only upgrade under these assumptions could have achieved that frequency in that sample.
