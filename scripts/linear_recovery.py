"""Exploratory OLS filter. Research only, with no execution or brokerage interface."""

import json
from dataclasses import dataclass
from pathlib import Path

import numpy as np
from sklearn.linear_model import LinearRegression

from prop.cycles import Account, IDLE, Scenario
from prop.micro_proxy import allowed, path, setup
from scripts.cycle_study import HASH, PRIMARY, panel, rolls
from scripts.futures_catalog import download

MIN_HISTORY = 20
POLICIES = ("original", "matched", "mean", "ols")
STRESSES = {"base": (1, 0), "double": (2, 0), "late": (1, 1)}


@dataclass(frozen=True)
class Forecast:
    n: int
    mean: float
    predicted: float
    actual: float


def features(bars):
    """Opening and recovery returns in bp, last observation at 10:59 Eastern."""
    return (
        10_000 * (bars[28][3] / bars[0][0] - 1),
        10_000 * (bars[88][3] / bars[59][3] - 1),
    )


def walk_forward(data):
    """Predict first. Only completed recovery setups enter the next day's training."""
    x, y, forecasts = [], [], {}
    for day in sorted(data):
        if day.year == 2024:
            raise ValueError("Holdout must be excluded")
        bars = data[day]
        idea = setup(bars, "recovery")
        if idea is None:
            continue
        row = features(bars)
        estimate = None
        if len(y) >= MIN_HISTORY:
            model = LinearRegression().fit(x, y)
            estimate = float(model.predict([row])[0])
        # Counterfactual net P&L for the setup, even if an account would skip it.
        net = path(idea, 1).net
        if estimate is not None:
            forecasts[day] = Forecast(len(y), float(np.mean(y)), estimate, net)
        x.append(row)
        y.append(net)
    return forecasts


def accepts(policy, forecast):
    if policy == "original":
        return True
    if policy == "matched":
        return forecast is not None
    if policy == "mean":
        return forecast is not None and forecast.mean > 0
    if policy == "ols":
        return forecast is not None and forecast.predicted > 0
    raise ValueError("Unknown policy")


def replay(data, days, forecasts, policy, cost=1, delay=0):
    account = Account(Scenario())
    changes = []
    for day in days:
        trade = IDLE
        if accepts(policy, forecasts.get(day)):
            idea = setup(data[day], "recovery", delay)
            if allowed(idea, account.equity, account.budget(day), cost):
                trade = path(idea, cost)
        account.settle(day, trade)
        changes.append(trade.net)
        if account.breached:
            break
    changes.extend([0.0] * (len(days) - len(changes)))
    return account.report(), np.asarray(changes)


def paired_interval(differences, draws=5000):
    """Conditional sensitivity of realized P&L, without refitting or changing risk paths."""
    rng = np.random.default_rng(42)
    totals = np.zeros(draws)
    for sample in differences:
        # Draw whole paired ten-session blocks within each separate half year.
        windows = np.lib.stride_tricks.sliding_window_view(sample, 10)
        picks = rng.integers(len(windows), size=(draws, (len(sample) + 9) // 10))
        totals += windows[picks].reshape(draws, -1)[:, :len(sample)].sum(axis=1)
    return np.percentile(totals, [2.5, 97.5]).tolist()


def diagnostics(data, days, forecasts):
    rows = [forecasts[d] for d in days if d in forecasts]
    if not rows:
        raise ValueError("No matched recovery signals")
    return {
        "sessions": len(days),
        "signals": sum(setup(data[d], "recovery") is not None for d in days),
        "scored": len(rows),
        "initial_training": rows[0].n,
        "last_training": rows[-1].n,
        "positive_ols": sum(row.predicted > 0 for row in rows),
        "mean_rmse": round(float(np.mean([(r.mean - r.actual)**2 for r in rows])**0.5), 2),
        "ols_rmse": round(float(np.mean([(r.predicted - r.actual)**2 for r in rows])**0.5), 2),
    }


def study(data, reference):
    periods = dict(rolls(data))
    # Keep the 2024 holdout sealed. Stop after the second primary sample.
    last_day = periods[PRIMARY[-1]][-1]
    forecasts = walk_forward({d: bars for d, bars in data.items() if d <= last_day})
    details = {key: diagnostics(data, periods[key], forecasts) for key in PRIMARY}
    output = {"sha256": HASH, "minimum": MIN_HISTORY, "samples": details, "trials": {}}
    for trial, (cost, delay) in STRESSES.items():
        results = {policy: {} for policy in POLICIES}
        differences = []
        for key in PRIMARY:
            changes = {}
            for policy in POLICIES:
                result, changes[policy] = replay(data, periods[key], forecasts, policy, cost, delay)
                results[policy][key] = result
            # Check that the original run agrees with the archived, unfiltered replay.
            label = f"recovery_{cost}x" + ("_late" if delay else "")
            prior = reference[label]["windows"][key]
            if any(v != prior[k] for k, v in results["original"][key].items()):
                raise ValueError("Prior comparison changed")
            differences.append(changes["ols"] - changes["matched"])
        output["trials"][trial] = {
            "periods": results,
            "net": {p: sum(r["pnl"] for r in rows.values()) for p, rows in results.items()},
            "ols_minus_matched": float(sum(x.sum() for x in differences)),
            "paired_block_range": paired_interval(differences),
        }
    return output


def main():
    ref = json.loads(Path("experiments/independent-50k-v1.json").read_text())
    if ref["data_sha256"] != HASH:
        raise ValueError("Reference and input source differ")
    result = study(panel(download()), ref["results"])
    Path("var").mkdir(exist_ok=True)
    Path("var/linear_recovery.json").write_text(json.dumps(result, indent=2, allow_nan=False))
    print("SAMPLES", json.dumps(result["samples"]))
    for name, info in result["trials"].items():
        print("TRIAL", name, json.dumps(info, allow_nan=False))


if __name__ == "__main__":
    main()
