"""Offline first-break study. --explain reads the frozen daily decisions without networking."""
import argparse
import csv
from collections import defaultdict
from dataclasses import asdict
from datetime import date
import json
from pathlib import Path

import numpy as np

from prop.breakout import prepare
from prop.regime_risk import block_indices
from prop.vwap_replay import Policy, metrics, replay
from scripts.breakout_diagnostics import decisions, labels, limits, matched
from scripts.cycle_study import HASH, PRIMARY, panel, rolls
from scripts.futures_catalog import download
from scripts.opening_pressure_study import attribute
from scripts.regime_study import stress_stats
from scripts.vwap_study import EVENT_PATH

FROZEN = "f90b305107619864faecad2649a8ba8be7143eec"
PLANS = {
    "cash": (5, Policy(signal="cash")),
    "price": (5, Policy(threshold=0.)),
    "main": (5, Policy()),
    "hourly_price": (60, Policy(threshold=0.)),
    "hourly": (60, Policy()),
    "single": (5, Policy(mode="single")),
    "unknown": (5, Policy(mode="funded")),
    "low": (5, Policy(threshold=1.)),
    "high": (5, Policy(threshold=1.5)),
    "double": (5, Policy(cost=2)),
    "late": (5, Policy(delay=1)),
    "both": (5, Policy(delay=1, cost=2)),
    "impact": (5, Policy(impact=True)),
    "skip_events": (5, Policy(skip_events=True)),
    "price_double": (5, Policy(threshold=0., cost=2)),
}


def historical(days, grids, events):
    rows, trades, trace = {}, {}, {}
    for name, (step, policy) in PLANS.items():
        rows[name], trades[name] = replay(days, grids[step], policy, events,
                                          trace=trace if name == "main" else None)
    main = rows["main"]
    main["metrics"] = metrics(main, trades["main"], days, rows["price"]["daily"])
    main["attribution"] = attribute(trades["main"])
    a, b = ({t["day"]: t["entry_et"] for t in trades[name]} for name in ("main", "hourly"))
    common = a.keys() & b.keys()
    main["vs_hourly"] = {
        "same_trade_day": len(common), "same_entry": sum(a[d] == b[d] for d in common),
        "earlier_entry": sum(a[d] < b[d] for d in common),
        "volume_effect_difference": main["pnl"] - rows["price"]["pnl"]
        - rows["hourly"]["pnl"] + rows["hourly_price"]["pnl"],
    }
    for row in rows.values():
        del row["daily"]
    return rows, list(decisions(days, grids[5], trace, trades["main"]))


def boot(samples, width, draws=5000):
    counts = {}
    pool = defaultdict(lambda: np.zeros(draws))
    for i, (key, (days, grids)) in enumerate(samples.items()):
        indices = block_indices(days, len(days), width, draws, 7020 + width + i).tolist()
        counts[key] = {}
        for name in ("main", "double", "price", "hourly"):
            step, policy = PLANS[name]
            paths = np.array([replay(days, grids[step], policy, sample=idx) for idx in indices])
            counts[key][name] = stress_stats(paths)
            pool[name] += paths[:, 0]
    tail = 2.5 / 3
    intervals = {other: np.percentile(pool["main"] - pool[other],
                                      [tail, 2.5, 50, 97.5, 100-tail]).round(2).tolist()
                 for other in ("cash", "price", "hourly")}
    return {"paths": draws, "counts": counts, "difference": intervals}


def run(data):
    event_map = json.loads(EVENT_PATH.read_text())["dates"]
    events = {date.fromisoformat(s) for group in event_map.values() for s in group}
    book = prepare(data)
    cohorts = dict(rolls(data))
    summary, samples, ledger = {}, {}, []
    for key, days in cohorts.items():
        grids = {step: [book[d][step] for d in days] for step in (5, 60)}
        rows, record = historical(days, grids, events)
        summary[key] = {"history": rows}
        if key in PRIMARY:
            ledger.extend(record)
            samples[key] = (days, grids)
    if tuple(samples) != PRIMARY:
        raise ValueError("Missing primary period")
    simulations = {str(w): boot(samples, w) for w in (10, 5)}
    # All labels and hindsight bounds are isolated from the decision path.
    for key, (days, grids) in samples.items():
        summary[key]["labels"] = labels(days, grids[5], data)
        summary[key]["matched"] = matched(days, grids[5])
    ceilings = limits(data, book, cohorts)
    for key, bounds in ceilings.items():
        for name, upper in (("main", "confirmed"), ("price", "breakout"), ("hourly", "hourly"),
                            ("single", "single"), ("double", "double"),
                            ("late", "late"), ("both", "both")):
            observed = summary[key]["history"][name]["block_pnl"]
            if any(a > b for a, b in zip(observed, bounds[upper]["net_or_gross"])):
                raise ValueError("Inconsistent execution bound")
    return {
        "data_sha256": HASH, "protocol": FROZEN, "primary": list(PRIMARY),
        "assumptions": "NQ proxy. Conditional simulated long MNQ. No known funding or orders.",
        "policies": {k: {"step": s, "execution": asdict(p)} for k, (s, p) in PLANS.items()},
        "periods": summary, "ceilings": ceilings, "bootstrap": simulations,
    }, ledger


def explain(day, path=Path("experiments/breakout-v1.csv")):
    with path.open(encoding="utf8", newline="") as stream:
        records = [r for r in csv.DictReader(stream) if r["day"] == str(day)]
    if len(records) != 1:
        raise ValueError("Expected one audited session in Jul-Dec 2023 or Jan-Jun 2025")
    r = records[0]
    reason = {
        "no_setup": "No close above the prior 20-minute high at any checkpoint.",
        "warmup": "Fewer than 20 matching prior sessions. No retry.",
        "volume": "Five-minute volume below 1.25 times the historical median. No retry.",
        "risk_or_capacity": "No whole contract fits the remaining simulated risk budget.",
        "fill": "Breakout and volume pass. Whole contracts fit the simulated risk budget.",
        "terminated": "Account terminated earlier.",
    }
    return {"mode": "historical NQ proxy only", "explanation": reason[r["status"]], **r}


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--explain", type=date.fromisoformat, metavar="YYYY-MM-DD")
    args = parser.parse_args()
    if args.explain:
        print(json.dumps(explain(args.explain), indent=2))
        return
    result, ledger = run(panel(download(), with_volume=True))
    root = Path("var")
    root.mkdir(exist_ok=True)
    raw = json.dumps(result, sort_keys=True, separators=(",", ":"), allow_nan=False)
    (root / "breakout.json").write_text(raw + "\n", encoding="utf8")
    with (root / "breakout.csv").open("w", encoding="utf8", newline="") as f:
        writer = csv.DictWriter(f, fieldnames=ledger[0].keys(), lineterminator="\n")
        writer.writeheader()
        writer.writerows(ledger)
    for i in range(0, len(raw), 3000):
        print("SUMMARY", i, raw[i:i+3000])
    for line in (root / "breakout.csv").read_text().splitlines():
        print("TRADE", line)


if __name__ == "__main__":
    main()
