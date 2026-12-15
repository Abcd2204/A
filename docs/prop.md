# Evaluation and funded-account research

**NO VALIDATED EDGE. The programme is not economically viable.** No supported positive net payout has been demonstrated. This is the current decision under the evidence requirement. It does not estimate anyone's actual earnings.

The simulator has no account, purchase, registration, automation or order interface. It performs an offline comparison. No name, version, command option or statistical result authorizes deployment.

## Running the simulator

Supply one row per US session, including idle sessions. Use complete, chronologically held-out strategy returns **after** commissions, fees, spread, slippage, partial fills and execution constraints. Increase execution costs in the upstream replay for a stress run. Do not subtract trading costs twice. Exclude account fees and HKD conversion here. The simulator applies those separately.

```sh
python -m prop --input var/oos.csv --rules config/prop/hypothetical-v1.json --paths 500 --horizon 252 --block 10 --seed 42 > var/prop-report.json
```

Use `--historical-oos` only for a validated historical out-of-sample series. This is a provenance declaration, never independent verification. The default is synthetic or unverified. Example CSV schema with fabricated **test inputs only** follows. A two-row fixture needs `--block 1`.

```csv
date,net_return,orders,traded,overnight,weekend,news_trade,marks
2025-01-02,0.001,1,true,true,false,false,"[-0.002,0.0005]"
2025-01-03,-0.002,1,true,false,false,false,"[0.001,-0.001]"
```

Call `prop.compare(returns, events=events, rules=prop.Rules.load(path))` in Python. Supply fractional net returns indexed by sorted unique timezone-naive session dates. Optional events must match that index exactly. The upstream calendar validator is responsible for complete market coverage. Missing values, duplicate dates or missing fields required by an enabled restriction fail the run.

| Event | Meaning |
|---|---|
| orders | Nonnegative integer count of submissions that session, including unfilled orders |
| traded | Boolean indicating trades that count toward minimum activity. Absent this field, orders proxy activity. Without either field the weaker proxy is a nonzero return |
| overnight | Any open exposure or pending order at session close. Required for flat checks or overnight prohibition |
| weekend | Exposure crossing the weekend, including a holiday-adjusted close. Required when weekends alone are prohibited |
| news_trade | Trade occurred during a restricted news window, from a timestamped event calendar and trade ledger. Required when prohibited |
| marks | JSON array of ordered intraday fractional returns **from the prior close**, including fees, followed implicitly by the closing return. Required for intraday checks. Missing observations between marks can hide breaches |

Daily OHLC cannot reveal the order of price extremes, order counts or news-window activity. Do not infer intraday paths from the daily close. For the CLI, supply actual booleans as true and false.

## Interpreting scenarios

Copy and version `config/prop/hypothetical-v1.json` for alternative assumptions. All amounts are USD. The default parameters are constructed research assumptions with no firm affiliation. The initial nominal USD 10,000 account has USD 600 of initial permitted loss under the tighter of its static and trailing constraints. USD 200 is the one-session limit. Neither number is owned capital. The trader's external cash risk comes from fees and subscriptions.

1. Simulated session P&L equals the supplied fractional return times the smaller of opening balance and nominal amount. This caps notional exposure and assumes an unlevered upstream strategy. Daily loss is relative to opening equity. The binding floor is the larger of nominal less static drawdown and peak equity less trailing allowance. Set the latter allowance to null to disable trailing. Each clock checks the close and optionally all intraday marks. A touch breaches. Prohibited events, a breach or expiration terminate the attempt.
2. The best positive session must contribute at most the configured fraction of net profit in the current cycle. Minimum active sessions, target and optional flatness are checked at the evaluation close. The final allowed session can pass. Failed evaluations can restart at nominal the next session up to the configured reset count. Resets incur a fee. No automatic purchases occur. The simulation includes no funded retries.
3. A passed evaluation starts a fresh funded simulation next session. Evaluation profit stays behind. Each withdrawal requires the configured interval, cycle trading days, consistency and optional flatness. Gross withdrawal is capped by the configured maximum, surplus over required retained profit and headroom above the loss floor. It must meet the minimum. The account loses the gross withdrawal, the trader receives their split less the fee and the high-water mark persists. Withdrawals restart the consistency cycle. No terminal value accrues to unwithdrawn balances.
4. Evaluation cost includes entry, resets and evaluation-period subscriptions. Subscriptions bill at the start of each 21-session period until termination. Total fees also include funded subscriptions and withdrawal charges. The net USD figure converts HKD cash flows back at the reference rate. The pre-FX USD figure omits only conversion. Default assumptions are 7.8 HKD/USD and 25 bps per conversion, configurable by `--fx` and `--fx-bps`. HKD received per USD is rate times one minus spread. HKD required per USD fee is rate divided by one minus spread. No taxes, interest, variable exchange rates or counterparty-default model.
5. Each personal-capital scenario compounds the same sampled net return path. Equity is measured at HKD liquidation value, with round-trip conversion drag first shown in month one. This compares mark-to-market changes with cash distributed by the programme. It ignores capital-dependent lot sizes and fee minima. Rerun the upstream strategy at each size for executable portfolio estimates.

The original chronological replay is separate from moving-block resampling. Each bootstrap path draws uniformly among all overlapping, contiguous blocks with replacement. Events travel with returns. Only the end of the last block is truncated. This preserves short dependence inside a block while breaking longer relationships. Exposure at block boundaries and at a phase reset can be inconsistent. A transferred daily return stream cannot re-create trades, compliance or market impact. Use several defensible block lengths as sensitivity checks.

Pass probability counts any evaluation pass by the horizon. Time to pass is conditional on passing and includes failed attempts. Termination counts a final failed evaluation or funded termination. A path may both pass and terminate. Payout probability counts any distribution, even if fees dominate. Paths awaiting completion are censored. Monthly statistics pool full 21-session periods, including zero cash flows after termination. Any partial last month only affects horizon totals. The risk-adjusted cash-flow ratio is mean monthly net HKD divided by population standard deviation times √12. A zero denominator returns null. Dependence and lumpy payouts limit annualization. The 5th–95th percentile ranges describe simulated outcomes or path-level target hit fractions. They cannot bound real-world probabilities or account for selection bias. More bootstrap paths create no additional historical evidence.

## Separate official rule screen

[Trade The Pool Program Terms](https://tradethepool.com/program-terms/) were accessible on 2026-12-15 UTC. The product page returned HTTP 403. The versioned MAX Swing USD 10,000 snapshot stores only the verified subset and lists unresolved terms. Source sections include Account-Specific Parameters, Consistency/Validity Rules, Payouts and Automated Trading. The provider describes simulated activity and discretionary review. Automation is described as revocable and in beta. No individual permission or eligibility was established.

`prop.max_swing_screen(prop.Evidence(...))` checks potential blockers, including position-level consistency, the base calendar deadline before extensions, valid profit, minimum positions and payout restrictions. For a funded screen, calendar days are counted from the previous payout or initial funded start. For evaluation, supply elapsed evaluation days. An empty blocker list confers no eligibility. Official probabilities are null. The hypothetical engine rejects this partial configuration. Its daily consistency rule cannot substitute for a position-level ledger. Full current prices, account terms, intraday equity, operational permissions and review outcomes remain unverified. Recheck the controlling terms and preserve a new version before relying on any change.
