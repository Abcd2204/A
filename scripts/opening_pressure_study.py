"""Offline replay of the pre-specified morning pressure test. No model search."""
import csv
from collections import Counter, defaultdict
from dataclasses import asdict
from datetime import date
import json
from pathlib import Path

import numpy as np

from prop.opening_pressure import (
    LateSession, capacity_bucket, ceiling_windows, daily_ceiling, gate, prepare_late,
)
from prop.regime_risk import block_indices
from prop.vwap_replay import Policy, metrics, replay
from scripts.audit_pressure import audit_limits
from scripts.cycle_study import HASH, PRIMARY, panel, rolls
from scripts.futures_catalog import download
from scripts.regime_study import stress_stats
from scripts.vwap_study import EVENT_PATH

DRAWS = 5000
FROZEN = "e160f23494b9ccfb80acadbadd73b45a2fd4d7c2"
BASE = Policy(signal="timed")
PLANS = {
    "cash": (0, Policy(signal="cash")),
    "timed": (0, BASE),
    "negative": (-1, BASE),
    "positive": (1, BASE),
    "one": (1, Policy(signal="timed", mode="single")),
    "unverified": (1, Policy(signal="timed", mode="funded")),
    "double": (1, Policy(signal="timed", cost=2)),
    "delay": (1, Policy(signal="timed", delay=1)),
    "both": (1, Policy(signal="timed", cost=2, delay=1)),
    "impact": (1, Policy(signal="timed", impact=True)),
    "skip_events": (1, Policy(signal="timed", skip_events=True)),
    "timed_double": (0, Policy(signal="timed", cost=2)),
    "negative_double": (-1, Policy(signal="timed", cost=2)),
}


def paired_histories(tapes, width, draws=DRAWS):
    """Same sampled sessions across policies, recompute cash and risk on every draw."""
    pnl = defaultdict(lambda: np.zeros(draws))
    samples = {}
    for i, (name, (days, sides)) in enumerate(tapes.items()):
        indices = block_indices(days, len(days), width, draws, 1800 + width + i).tolist()
        samples[name] = {}
        for label in ("positive", "timed", "negative", "double"):
            side, policy = PLANS[label]
            distribution = np.array([replay(days, sides[side], policy, sample=idx)
                                     for idx in indices])
            samples[name][label] = stress_stats(distribution)
            pnl[label] += distribution[:, 0]
    ranges = {}
    tail = 2.5 / 3
    for other in ("cash", "timed", "negative"):
        delta = pnl["positive"] - pnl[other]
        ranges[other] = np.percentile(delta, [tail, 2.5, 50, 97.5, 100-tail]).round(2).tolist()
    return {"draws": draws, "counts": samples, "pooled_delta": ranges}


def sign_diagnostics(days, sessions, draws=1000):
    """Pair frequency and size potential retrospectively, without fitting a signal."""
    groups = defaultdict(list)
    unit = defaultdict(list)
    for i, s in enumerate(sessions):
        qty = capacity_bucket(s)
        if qty:
            groups[qty].append(i)
            unit[str(s.sign)].append(s.timed.fills[1, 0][1].net)
    counts = {k: sum(sessions[i].sign == 1 for i in idx) for k, idx in groups.items()}
    rng = np.random.default_rng(273)
    empty = [LateSession(None, 0)] * len(days)
    results = []
    for _ in range(draws):
        picked = empty.copy()
        for k, idx in groups.items():
            for j in rng.choice(idx, counts[k], replace=False):
                picked[j] = sessions[j]
        row, _ = replay(days, picked, BASE)
        results.append([row["pnl"], row["trades"], row["contracts"]])
    return {
        "early_close": sum(s.timed is None for s in sessions),
        "full_signs": dict(Counter(str(s.sign) for s in sessions if s.timed)),
        "one_lot_if_eligible": {k: {"n": len(values), "mean": round(float(np.mean(values)), 4)}
                                for k, values in unit.items()},
        "eligible_positive_by_size": {str(k): n for k, n in counts.items()},
        "placebo_draws": draws,
        "pnl_trades_contracts": np.percentile(results, [2.5, 50, 97.5], axis=0).round(2).tolist(),
    }


def attribute(audit):
    net = sum(t["net"] for t in audit)
    months = defaultdict(float)
    for trade in audit:
        months[trade["day"][:7]] += trade["net"]
    return {"traded_months": dict(months),
            "without_top_win": net - max([0.] + [t["net"] for t in audit]),
            "without_best_positive_month": net - max([0.] + list(months.values()))}


def historical(days, sides, events):
    rows, trades = {}, {}
    for label, (side, policy) in PLANS.items():
        rows[label], trades[label] = replay(days, sides[side], policy, events)
    main = rows["positive"]
    main["metrics"] = metrics(main, trades["positive"], days, rows["timed"]["daily"])
    main["attribution"] = attribute(trades["positive"])
    for row in rows.values():
        del row["daily"]
    return rows, trades["positive"]


def run(data):
    book = prepare_late(data)
    events = json.loads(EVENT_PATH.read_text())["dates"]
    dates = {date.fromisoformat(d) for group in events.values() for d in group}
    primary, periods, ledger = {}, {}, []
    for key, days in rolls(data):
        sides = {s: [gate(book[d], s) for d in days] for s in (0, -1, 1)}
        rows, audit = historical(days, sides, dates)
        periods[key] = {"history": rows}
        if key in PRIMARY:
            primary[key] = days, sides
            periods[key]["diagnostics"] = sign_diagnostics(days, sides[0])
            for trade in audit:
                trade.pop("rvol")
                ledger.append({"period": key, **trade})
    if tuple(primary) != PRIMARY:
        raise ValueError("Primary samples required")
    resampled = {str(w): paired_histories(primary, w) for w in (10, 5)}
    # Bounds are computed separately, after every trading decision is finished.
    bounds = {day: daily_ceiling(bars) for day, bars in data.items()}
    for key, days in rolls(data):
        limits = ceiling_windows([bounds[d] for d in days])
        periods[key]["ceilings"] = limits
        for name, subset in (("positive", "positive_only"), ("timed", "close_only"),
                             ("negative", "close_only"), ("one", "single"),
                             ("double", "double"), ("delay", "late"), ("both", "both")):
            actual = periods[key]["history"][name]["block_pnl"]
            upper = limits[subset]["net_or_gross"]
            if any(a > b for a, b in zip(actual, upper)):
                raise ValueError("Replay exceeded execution ceiling")
    return {
        "protocol": FROZEN, "data_sha256": HASH, "primary": list(PRIMARY),
        "assumptions": "Exploratory NQ proxy, no verified MNQ fills or margin. No live orders.",
        "plans": {k: {"sign": s, "execution": asdict(p)} for k, (s, p) in PLANS.items()},
        "periods": periods, "resampled": resampled,
    }, ledger


def main():
    data = panel(download())
    result, ledger = run(data)
    print("Independent net bounds checked:", audit_limits(data, result["periods"]))
    path = Path("var")
    path.mkdir(exist_ok=True)
    raw = json.dumps(result, allow_nan=False, sort_keys=True, separators=(",", ":"))
    (path / "pressure.json").write_text(raw + "\n", encoding="utf8")
    with (path / "pressure.csv").open("w", newline="", encoding="utf8") as stream:
        if ledger:
            writer = csv.DictWriter(stream, fieldnames=ledger[0].keys(), lineterminator="\n")
            writer.writeheader()
            writer.writerows(ledger)
    for i in range(0, len(raw), 3000):
        print("SUMMARY", i, raw[i:i+3000])
    for line in (path / "pressure.csv").read_text().splitlines():
        print("TRADE", line)


if __name__ == "__main__":
    main()
