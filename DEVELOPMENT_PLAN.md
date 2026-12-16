# Development plan and acceptance gates

Keep GitHub as the durable source of code, configuration and sanitized experiment summaries. See [PROGRESS.md](PROGRESS.md) for executed checks. Each phase below has an offline software gate and, where relevant, a separate unverified external gate. Only offline acceptance permits further offline development. Broker and economic conclusions require their own evidence.

| Phase | Software gate | Remaining evidence or next decision |
|---|---|---|
| 1 Foundation | Locked Python environment, reproducible seed and initial validation | Verify new environments in CI before relying on them |
| 2 Data | Complete panels, calendar, provenance, malformed-page rejection, recovery | Obtain authorized point-in-time history, actions, actual fees and coverage. Reconcile sample prices independently |
| 3 Backtesting | Causal fills, settlement, commissions, inventory and failure-path regression tests | Calibrate fills on timestamped data. Validate holiday exceptions and payment ledgers |
| 4 Statistical research | Nine fixed comparisons, diagnostics, stress grid, immutable partitions | Pre-register universe, costs and independent trials. Reject insufficient history or unstable net returns |
| 5 Machine learning | Purged expanding folds, calibration, drift and baseline comparison | Require independent incremental after-cost evidence before designing executable signals |
| 6 Portfolio and risk | Constrained allocations and independent risk gates | Review sector mapping, lot constraints, turnover and extreme scenarios with actual account rules |
| 7 Terminal | Browser, API, source isolation and stop tests | Secure any private deployment, monitor health and verify access controls independently |
| 8 Paper | Mocked adapter, restart, reconciliation and incident rehearsals | Check account eligibility and automation rights. Only then start a supervised forward evaluation on a dedicated host |
| 9 Deployment | Reproducible local build, offline container and recovery drill | Real deployment blocked. Require at least three months of paper data, adequate independent observations and all risk-policy approvals |
| Prop extension | Rule validation, cash-flow state machines, bootstrap, personal comparison | Verify every current official rule, fee, news calendar, mark and permission before interpreting a named programme |

## Continuation

1. Start with a reviewed Git revision and clean worktree. Preserve local changes, registry and source rights. Use isolated branches for data, execution, replay, alpha, programme and UI changes. Keep shared contracts under review.
2. Run the relevant tests before integration. Run the complete offline suite, build, CLI checks and browser flows before delivery. Log regressions and failed studies alongside passing runs.
3. Freeze the approved research plan before viewing final evidence. Never select on an inspected holdout or search until a target is met.
4. Keep live and prop execution disabled. No task, test, model, scheduled job or configuration may promote a strategy automatically.
