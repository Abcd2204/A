"""Conditional scenario statistics from aligned moving blocks of complete sessions."""

import math
from collections import Counter

import numpy as np
import pandas as pd

from .engine import MONTH, prepare, simulate
from .rules import VERDICT, Rules, max_swing_screen

CAPITALS = (10000, 20000, 30000, 40000, 50000)
TARGETS = (1000, 3000, 5000)


def _range(values):
    return np.quantile(values, [0.05, 0.95]).tolist()


def _monthly(net):
    sigma = float(net.std())
    mean = float(net.mean())
    return {
        "mean_net_hkd": mean,
        "p05_p95_net_hkd": _range(net),
        "annualized_cashflow_ratio": math.sqrt(12) * mean / sigma if sigma > 1e-9 else None,
        "loss_probability": float((net < 0).mean()),
        "target_probability": {str(t): float((net >= t).mean()) for t in TARGETS},
        "p05_p95_path_hit_fraction": {str(t): _range((net >= t).mean(axis=1)) for t in TARGETS},
    }


def _personal(sampled, fx, spread):
    # Mark personal equity at liquidation value. Show both conversion costs in month one.
    wealth = (
        np.cumprod(1 + sampled, axis=1)[:, MONTH - 1 :: MONTH]
        / fx
        * (1 - spread)
        * fx
        * (1 - spread)
    )
    if not np.isfinite(wealth).all() or wealth.max() > 1e140:
        raise ValueError("Extreme compounded wealth. Verify fractional return units.")
    change = np.diff(wealth, axis=1, prepend=np.ones((len(wealth), 1)))
    return {str(cap): _monthly(cap * change) for cap in CAPITALS}


def _blocks(rng, size, paths, horizon, block):
    start = rng.integers(0, size - block + 1, size=(paths, math.ceil(horizon / block)))
    return (start[..., None] + np.arange(block)).reshape(paths, -1)[:, :horizon]


def compare(
    returns: pd.Series,
    *,
    events: pd.DataFrame | None = None,
    rules: Rules | None = None,
    paths: int = 500,
    horizon: int = 252,
    block: int = 10,
    seed: int = 42,
    fx: float = 7.8,
    fx_bps: float = 25,
    historical_oos: bool = False,
) -> dict:
    """Use strategy returns already net of execution costs. See docs/prop.md for assumptions."""
    if not all(type(x) is int for x in (paths, horizon, block, seed)) or not (
        1 <= paths <= 5000
        and MONTH <= horizon <= 1260
        and 0 < block <= len(returns)
        and seed >= 0
        and paths * horizon <= 2_000_000
        and 0 < fx <= 1e4
        and 0 <= fx_bps < 10000
        and type(historical_oos) is bool
    ):
        raise ValueError("Invalid simulation size, rates, seed or source")
    rules = rules or Rules.load()
    sessions = prepare(returns, events, rules)
    if max(len(d.marks) for d in sessions) * paths * horizon > 20_000_000:
        raise ValueError("Reduce paths or horizon for intraday marks")
    observed = simulate(sessions, rules)
    indices = _blocks(np.random.default_rng(seed), len(sessions), paths, horizon, block)
    amounts = np.zeros((paths, horizon))
    charges = np.zeros_like(amounts)
    passes, costs, failures = [], [], []
    breaches = Counter()
    pending = funded_failures = 0
    for i, row in enumerate(indices):
        out = simulate([sessions[j] for j in row], rules)
        if out.pass_session is not None:
            passes.append(out.pass_session)
        pending += int(out.pass_session is None and out.termination is None)
        if out.termination:
            failures.append(out.termination)
            funded_failures += int(out.pass_session is not None)
        breaches.update(out.breaches)
        costs.append(out.evaluation_cost)
        amounts[i] = out.payouts
        charges[i] = out.fees

    spread = fx_bps / 10000
    net_usd = (amounts - charges).sum(axis=1)
    net_hkd = amounts * fx * (1 - spread) - charges * fx / (1 - spread)
    n_months = horizon // MONTH
    monthly = net_hkd[:, : n_months * MONTH].reshape(paths, n_months, MONTH).sum(axis=2)
    sampled = returns.to_numpy(dtype=float)[indices]
    warnings = [
        "Hypothetical rules only. No evidence of eligibility, firm approval or collection.",
        "Path ranges are conditional scenarios, not confidence intervals on future outcomes.",
        "Block joins, phase resets and transferred net returns approximate positions and costs.",
        "Fixed FX and 21-session months. Monthly outcomes include zeros after termination.",
    ]
    if not historical_oos:
        warnings.append("Synthetic or unverified returns. No inference about real profitability.")
    if len(sessions) < 252 or len(sessions) < 20 * block:
        warnings.append("Short sample or too few independent blocks for statistical support.")
    if events is None or "orders" not in events:
        warnings.append("Nonzero returns proxy active sessions. Actual trade days are unknown.")
    elif "traded" not in events:
        warnings.append("Order counts proxy active sessions. Filled trade days are unknown.")
    if "end_of_day" in (rules.drawdown_check, rules.daily_check):
        warnings.append("Close-only limits cannot detect breaches between marks.")
    if np.mean(net_usd) <= 0 or net_hkd.sum(axis=1).mean() <= 0:
        reason = "Nonpositive estimated net payout."
    else:
        reason = "Statistically unsupported payout under hypothetical rules."
    return {
        "rules": rules.model_dump(),
        "simulation": {
            "source": "historical_oos_declared" if historical_oos else "synthetic_or_unverified",
            "sessions": len(sessions),
            "paths": paths,
            "horizon": horizon,
            "block": block,
            "seed": seed,
            "hkd_per_usd": fx,
            "fx_bps": fx_bps,
        },
        "initial_loss_budget_usd": min(
            rules.static_drawdown_usd, rules.trailing_drawdown_usd or rules.static_drawdown_usd
        ),
        "pass_probability": len(passes) / paths,
        "termination_probability": len(failures) / paths,
        "funded_termination_probability_if_passed": (
            funded_failures / len(passes) if passes else None
        ),
        "evaluation_termination_probability": (len(failures) - funded_failures) / paths,
        "payout_probability": float((amounts.sum(axis=1) > 0).mean()),
        "awaiting_evaluation_at_horizon_probability": pending / paths,
        "terminations": dict(Counter(failures)),
        "all_breaches_including_resets": dict(breaches),
        "mean_sessions_to_pass_if_passed": float(np.mean(passes)) if passes else None,
        "expected_evaluation_cost_usd": float(np.mean(costs)),
        "expected_total_fees_usd": float(charges.sum(axis=1).mean()),
        "expected_net_payout_usd_before_fx": float(net_usd.mean()),
        "expected_net_payout_usd": float(net_hkd.sum(axis=1).mean() / fx),
        "expected_net_payout_hkd": float(net_hkd.sum(axis=1).mean()),
        "p05_p95_net_payout_usd": _range(net_hkd.sum(axis=1) / fx),
        "monthly": _monthly(monthly),
        "personal": _personal(sampled, fx, spread),
        "historical_replay": {
            "pass_session": observed.pass_session,
            "termination": observed.termination,
            "stop_session": observed.stop_session,
            "withdrawals": observed.withdrawals,
            "fees_usd": float(observed.fees.sum()),
            "net_payout_usd": float(observed.payouts.sum() - observed.fees.sum()),
            "resets": observed.resets,
            "breaches": observed.breaches,
        },
        "official_screen": max_swing_screen(),
        "limitations": warnings,
        "decision": VERDICT,
        "reason": reason,
    }
