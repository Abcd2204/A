"""Frozen breakout loss study. No broker credentials, accounts or submission path."""
import csv
from dataclasses import asdict
from datetime import date
import json
from pathlib import Path

import numpy as np

from prop.loss_controls import CORE, account, prepare_variants, variants
from prop.regime_risk import block_indices
from scripts.breakout_diagnostics import decisions
from scripts.cycle_study import HASH, PRIMARY, panel, rolls
from scripts.futures_catalog import download
from scripts.loss_attribution import attribution, comparisons, totals
from scripts.regime_study import stress_stats
from scripts.vwap_study import EVENT_PATH


PROTOCOL = "30c29f72de169a9e4f645191481e0bcfb2243a29"


def paired(samples, width, draws=5000):
    """Pair paths within an episode and use distinct seeds between episodes."""
    pool = {k: np.zeros((draws, 2)) for k in CORE}
    counts = {}
    for i, (key, (days, tapes)) in enumerate(samples.items()):
        indices = block_indices(days, len(days), width, draws, 972 + width + i).tolist()
        counts[key] = {}
        for name, spec in CORE.items():
            paths = np.array([account(days, tapes, spec, sample=s) for s in indices])
            counts[key][name] = stress_stats(paths)
            pool[name][:, 0] += paths[:, 0]
            pool[name][:, 1] = np.maximum(pool[name][:, 1], paths[:, 1])
    ranges = {}
    for name in ("exit", "half", "combined"):
        delta = (pool[name] - pool["baseline"]) * np.array([1., -1.])
        tail = 2.5 / 6
        p = np.percentile(delta, [tail, 2.5, 50, 97.5, 100-tail], axis=0).round(2)
        ranges[name] = {"net_change": p[:, 0].tolist(), "drawdown_saved": p[:, 1].tolist(),
                        "both_better_count": int((delta > 0).all(axis=1).sum())}
    return {"draws": draws, "counts": counts, "paired": ranges}


def historical(days, tapes, events):
    trace, ledgers, history = {}, {}, {}
    for name, spec in variants().items():
        row, trades = account(days, tapes, spec, events=events,
                              trace=trace if name == "baseline" else None)
        history[name] = totals(row, trades)
        if name in CORE:
            ledgers[name] = trades
            history[name]["blocks"] = row["block_pnl"]
            history[name]["counts"] = row["counts"]
    return history, ledgers, trace


def run(data):
    event_map = json.loads(EVENT_PATH.read_text())["dates"]
    events = {date.fromisoformat(s) for group in event_map.values() for s in group}
    book, diagnostics = prepare_variants(data)
    samples, periods, baseline, ledger = {}, {}, [], []
    for key, days in rolls(data):
        tapes = {n: [book[day][n] for day in days] for n in (0, 1, 2, 3)}
        history, trades, trace = historical(days, tapes, events)
        periods[key] = {"history": history}
        if key in PRIMARY:
            baseline.extend(decisions(days, tapes[0], trace, trades["baseline"]))
            records = list(comparisons(days, book, diagnostics, trades, trace))
            periods[key]["attribution"] = attribution(records)
            ledger.extend(records)
            samples[key] = (days, tapes)
    if tuple(samples) != PRIMARY:
        raise ValueError("Missing primary periods")
    with Path("experiments/breakout-v1.csv").open(encoding="utf8", newline="") as f:
        old = list(csv.DictReader(f))
    actual = [{k: "" if v is None else str(v) for k, v in row.items()} for row in baseline]
    if old != actual:
        raise ValueError("Prior baseline changed")
    print("Archived decisions matched", len(old), flush=True)
    result = {
        "protocol": PROTOCOL, "primary": list(PRIMARY), "data_sha256": HASH,
        "variants": {k: asdict(v) for k, v in variants().items()}, "periods": periods,
        "simulation": {str(w): paired(samples, w) for w in (10, 5)},
        "limitations": "Exploratory NQ proxy only. Actual funding unknown. No orders.",
    }
    return result, ledger


def main():
    result, ledger = run(panel(download(), with_volume=True))
    root = Path("var")
    root.mkdir(exist_ok=True)
    raw = json.dumps(result, sort_keys=True, separators=(",", ":"), allow_nan=False)
    (root / "loss.json").write_text(raw + "\n", encoding="utf8")
    with (root / "loss.csv").open("w", encoding="utf8", newline="") as f:
        writer = csv.DictWriter(f, fieldnames=ledger[0].keys(), lineterminator="\n")
        writer.writeheader()
        writer.writerows(ledger)
    for i in range(0, len(raw), 3000):
        print("SUMMARY", i, raw[i:i+3000])
    for line in (root / "loss.csv").read_text().splitlines():
        print("TRADE", line)


if __name__ == "__main__":
    main()
