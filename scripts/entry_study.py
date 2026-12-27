"""Entry-only comparison with the original intraday sizing and exits."""
import csv
import json
from collections import defaultdict
from dataclasses import asdict
from datetime import date
from pathlib import Path

import numpy as np
from threadpoolctl import threadpool_limits

from prop.breakout import Candidate
from prop.entry_meta import COLUMNS, walk
from prop.regime_risk import block_indices
from prop.vwap_replay import Policy, replay
from scripts.breakout_diagnostics import decisions, matched
from scripts.cycle_study import HASH, PRIMARY, panel, rolls
from scripts.entry_scoring import audit, delta, scoring
from scripts.futures_catalog import download
from scripts.loss_attribution import totals
from scripts.regime_study import stress_stats
from scripts.vwap_study import EVENT_PATH

PROTOCOL = "709b08e56c7bb77f6db74824defcf19759fd1ec4"
PRICE = Policy(threshold=0.)
PLANS = {
    "cash": ("price", Policy(signal="cash")),
    "price": ("price", PRICE),
    "volume": ("price", Policy()),
    "strong": ("strong", PRICE),
    "ready_price": ("ready", PRICE),
    "ready_volume": ("ready", Policy()),
    "stacked": ("meta", Policy()),
    "unknown": ("meta", Policy(mode="funded", threshold=0.)),
    **{name: (name, PRICE) for name in COLUMNS},
}
for suffix, settings in {
    "double": {"cost": 2}, "late": {"delay": 1}, "both": {"cost": 2, "delay": 1},
    "impact": {"impact": True}, "no_events": {"skip_events": True},
}.items():
    for name in ("meta", "ready_price", "ready_volume"):
        rule, base = PLANS[name]
        label = suffix if name == "meta" else name + "_" + suffix
        PLANS[label] = rule, Policy(threshold=base.threshold, **settings)
for name in ("kalman", "hmm", "garch", "all", "strong", "volume", "price"):
    rule, base = PLANS[name]
    PLANS[name + "_double"] = (rule, Policy(threshold=base.threshold, cost=2))


def tapes(days, book, scores):
    result = {key: [] for key in ("price", "strong", "ready", *COLUMNS)}
    empty = Candidate(None, None)
    for day in days:
        d, session = scores[day], book[day]
        result["price"].append(session)
        result["strong"].append(session if d.strong_close else empty)
        result["ready"].append(session if d.scores else empty)
        for key in COLUMNS:
            result[key].append(session if d.scores and d.scores[key].accept else empty)
    return result


def historical(days, choices, events):
    rows, trades, traces = {}, {}, {"meta": {}, "volume": {}}
    for name, (rule, policy) in PLANS.items():
        row, fills = replay(days, choices[rule], policy, events, trace=traces.get(name))
        stats = totals(row, fills)
        rows[name] = {k: stats[k] for k in ("pnl", "worst_dd", "breached", "cycles", "best_cycle",
                                           "trades", "contracts", "costs", "profitable", "planned",
                                           "gains", "losses", "per_risk")}
        rows[name]["per_trade"] = round(row["pnl"]/len(fills), 4) if fills else None
        trades[name] = fills
    return rows, trades, traces


def boot(samples, width, draws=5000):
    counts = {}
    pool = defaultdict(lambda: np.zeros(draws))
    for i, (key, (days, grids)) in enumerate(samples.items()):
        indices = block_indices(days, len(days), width, draws, 7020 + width + i).tolist()
        counts[key] = {}
        for name in ("meta", "double", "ready_price", "ready_volume"):
            rule, policy = PLANS[name]
            paths = np.array([replay(days, grids[rule], policy, sample=idx) for idx in indices])
            counts[key][name] = stress_stats(paths)
            pool[name] += paths[:, 0]
    tail = 2.5 / 3
    intervals = {other: np.percentile(pool["meta"] - pool[other],
                                      [tail, 2.5, 50, 97.5, 100-tail]).round(2).tolist()
                 for other in ("cash", "ready_price", "ready_volume")}
    return {"paths": draws, "counts": counts, "difference": intervals}


def run(data):
    book, scores = walk(data)
    calendar = json.loads(EVENT_PATH.read_text())["dates"]
    events = {date.fromisoformat(s) for v in calendar.values() for s in v}
    samples, periods, prior, ledger = {}, {}, [], []
    for key, days in rolls(data):
        choices = tapes(days, book, scores)
        rows, trades, traces = historical(days, choices, events)
        periods[key] = {"history": rows, "quality": scoring(days, book, scores)}
        if key not in PRIMARY:
            continue
        samples[key] = days, choices
        prior.extend(decisions(days, choices["price"], traces["volume"], trades["volume"]))
        ledger.extend(audit(days, book, scores, trades, traces["meta"]))
        selected = [s.reclaim is not None for s in choices["meta"]]
        periods[key]["placebo"] = matched(days, choices["ready"], chosen=selected)
        periods[key]["versus"] = {k: delta(trades[k], trades["meta"])
                                   for k in ("volume", "ready_volume", "ready_price")}
    if tuple(samples) != PRIMARY:
        raise ValueError("Missing primary samples")
    with Path("experiments/breakout-v1.csv").open(encoding="utf8", newline="") as f:
        archived = list(csv.DictReader(f))
    actual = [{k: "" if v is None else str(v) for k, v in row.items()} for row in prior]
    if archived != actual:
        raise ValueError("Historical volume comparator changed")
    print("Reference decisions matched", len(prior), flush=True)
    return {
        "protocol": PROTOCOL, "primary": list(PRIMARY), "data_sha256": HASH,
        "assumptions": "Previously viewed NQ history, hypothetical MNQ, funding unverified.",
        "plans": {k: {"gate": gate, "policy": asdict(p)} for k, (gate, p) in PLANS.items()},
        "periods": periods, "simulation": {str(w): boot(samples, w) for w in (10, 5)},
    }, ledger


def main():
    with threadpool_limits(limits=1):
        result, ledger = run(panel(download(), with_volume=True))
    root = Path("var")
    root.mkdir(exist_ok=True)
    raw = json.dumps(result, sort_keys=True, separators=(",", ":"), allow_nan=False)
    (root / "entries.json").write_text(raw + "\n", encoding="utf8")
    with (root / "entries.csv").open("w", encoding="utf8", newline="") as f:
        writer = csv.DictWriter(f, fieldnames=ledger[0].keys(), lineterminator="\n")
        writer.writeheader()
        writer.writerows(ledger)
    for i in range(0, len(raw), 3000):
        print("SUMMARY", i, raw[i:i+3000])
    for line in (root / "entries.csv").read_text().splitlines():
        print("TRADE", line)


if __name__ == "__main__":
    main()
