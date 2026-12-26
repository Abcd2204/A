"""Fixed VWAP signal, funding and quantity comparisons. Never contacts an account."""
import csv
import json
from collections import defaultdict
from dataclasses import asdict, replace
from datetime import date
from pathlib import Path

import numpy as np

from prop.mnq_risk import size
from prop.regime_risk import block_indices
from prop.vwap_reclaim import prepare
from prop.vwap_replay import Policy, replay, metrics
from scripts.cycle_study import HASH, PRIMARY, panel, rolls
from scripts.futures_catalog import download
from scripts.regime_study import stress_stats

DRAWS = 5000
EVENT_PATH = Path("config/prop/macro-days-v1.json")


def plans():
    result = {
        "cash": Policy(signal="cash"),
        "timed": Policy(signal="timed"),
        "recovery": Policy(signal="recovery"),
        "legacy": Policy(mode="legacy"),
        "unverified": Policy(mode="funded"),
        "impact": Policy(impact=True),
        "no_events": Policy(skip_events=True),
    }
    for mode in ("single", "adaptive"):
        for rule, threshold in (("raw", 0.), ("low", 1.), ("main", 1.25), ("high", 1.5)):
            for label, cost, delay in (("base", 1, 0), ("double", 2, 0),
                                       ("late", 1, 1), ("both", 2, 1)):
                result[f"{mode}_{rule}_{label}"] = Policy(
                    mode=mode, threshold=threshold, cost=cost, delay=delay
                )
    return result


def ceilings(tape):
    """For each cohort calculate ex-post bounds for complete fixed windows."""
    n = len(tape) // 10
    names = ("single", "adaptive", "main", "single_late", "adaptive_late", "main_late")
    groups = np.array([s.bounds for s in tape[:10*n]]).reshape(n, 10, len(names)).sum(axis=1)
    return {
        label: {"possible": int((v >= 3000).sum()), "upper": v.tolist()}
        for label, v in zip(names, groups.T, strict=True)
    }


def matched_control(days, tape):
    """Retrospective placebo only. Match accepted counts by hour and nominal risk bucket."""
    groups = defaultdict(list)
    for i, session in enumerate(tape):
        t = session.reclaim
        if t is not None and t.trigger.relative is not None:
            units = size(t.trigger.width, 125., mode="adaptive")
            if units:
                groups[t.trigger.slot, units].append(i)
    plan = []
    for indices in groups.values():
        n = sum(tape[i].reclaim.trigger.relative >= 1.25 for i in indices)
        if n:
            plan.append((indices, n))
    if not plan:
        return {"status": "no eligible candidates"}
    rng = np.random.default_rng(912)
    control = Policy(threshold=0.)
    empty = [replace(s, reclaim=None) for s in tape]
    pnls, counts, lots = [], [], []
    for _ in range(1000):
        shuffled = list(empty)
        for indices, n in plan:
            for i in rng.choice(indices, n, replace=False):
                shuffled[i] = tape[i]
        row, _ = replay(days, shuffled, control)
        pnls.append(row["pnl"])
        counts.append(row["trades"])
        lots.append(row["contracts"])
    return {"status": "retrospective", "realizations": len(pnls),
            "pnl_p025_p50_p975": np.percentile(pnls, [2.5,50,97.5]).round(2).tolist(),
            "median_trades": float(np.median(counts)), "median_lots": float(np.median(lots)),
            "distinct_pnl": len(set(pnls))}


def random_control(days, tape):
    rng = np.random.default_rng(710)
    pnl, count = [], []
    for _ in range(1000):
        row, _ = replay(days, tape, Policy(signal="random"), randoms=rng.random(len(days)))
        pnl.append(row["pnl"])
        count.append(row["trades"])
    return {"realizations": len(pnl), "pnl_p025_p50_p975": np.percentile(pnl, [2.5,50,97.5]).tolist(),
            "median_trades": float(np.median(count)), "matched": matched_control(days, tape)}


def compare(tapes, trials, width):
    """Paired path simulations with fixed historical signals and fresh account state."""
    keys = ("adaptive_main_base", "adaptive_raw_base", "single_main_base",
            "adaptive_main_double", "adaptive_raw_double", "adaptive_low_base",
            "adaptive_high_base")
    if width == 5:
        keys = keys[:3]
    dist, pnl = {}, {}
    for i, k in enumerate(PRIMARY):
        days, tape = tapes[k]
        samples = block_indices(days, len(days), width, DRAWS, 424 + i).tolist()
        dist[k] = {}
        for name in keys:
            arr = np.array([replay(days, tape, trials[name], sample=x) for x in samples])
            dist[k][name] = stress_stats(arr)
            pnl[name] = pnl.get(name, 0) + arr[:, 0]
            print("SIM", width, k, name, json.dumps(dist[k][name]), flush=True)
    differences = {
        "vs_price_only": pnl[keys[0]] - pnl[keys[1]],
        "vs_one": pnl[keys[0]] - pnl[keys[2]],
    }
    if width == 10:
        differences.update(
            vs_price_double=pnl[keys[3]] - pnl[keys[4]],
            low_vs_price=pnl[keys[5]] - pnl[keys[1]],
            high_vs_price=pnl[keys[6]] - pnl[keys[1]],
        )
    ranges = {k: np.percentile(x, [.5, 2.5, 50, 97.5, 99.5]).round(2).tolist()
              for k, x in differences.items()}
    return {"counts": dist, "paired_ranges": ranges}


def overlap(rows):
    a, b = rows["adaptive_raw_base"], rows["adaptive_main_base"]
    x, y = (np.array(z["daily"]) for z in (a, b))
    correlation = float(np.corrcoef(x, y)[0, 1]) if x.std() and y.std() else None
    return {"correlation": correlation, "common_losses": int(((x < 0) & (y < 0)).sum()),
            "delta_vs_price": b["pnl"] - a["pnl"],
            "delta_vs_single": b["pnl"] - rows["single_main_base"]["pnl"]}


def run(data):
    cohorts = dict(rolls(data))
    # A separate short post-gap diagnostic, never counted as a six-month trial.
    cohorts["2025-09_short"] = [d for d in data if date(2025, 9, 1) <= d < date(2025, 12, 1)]
    book = prepare(data)
    tapes = {k: (days, [book[d] for d in days]) for k, days in cohorts.items()}
    bounds = {k: ceilings(tape) for k, (_, tape) in tapes.items()}
    calendar = json.loads(EVENT_PATH.read_text())
    events = {date.fromisoformat(d) for dates in calendar["dates"].values() for d in dates}
    trials = plans()
    report = {
        "data_sha256": HASH, "primary": list(PRIMARY), "paths": DRAWS,
        "assumption": "NQ minute proxy, conditional MNQ fills, funding unverified",
        "policies": {k: asdict(p) for k, p in trials.items()}, "historical": {},
        "ceilings": bounds, "random": {}, "volume_comparison": {},
    }
    print("BOUNDS", json.dumps(bounds), flush=True)
    audit = []
    for k, (days, tape) in tapes.items():
        rows, trades = {}, {}
        for name, p in trials.items():
            rows[name], trades[name] = replay(days, tape, p, events)
            if k in PRIMARY and name in ("single_main_base", "adaptive_main_base"):
                audit.extend({"period": k, "policy": name, **t} for t in trades[name])
        for name, row in rows.items():
            row["metrics"] = metrics(row, trades[name], days, rows["timed"]["daily"])
        report["historical"][k] = rows
        if k in PRIMARY:
            for day, session in zip(days, tape, strict=True):
                ticket = session.reclaim
                if ticket and ticket.trigger.relative is not None and ticket.trigger.relative >= 1.25:
                    print("QUALIFIED", k, day, ticket.trigger.width,
                          size(ticket.trigger.width, 125., mode="adaptive"))
        report["volume_comparison"][k] = overlap(rows)
        if k in PRIMARY:
            report["random"][k] = random_control(days, tape)
            print("RANDOM", k, json.dumps(report["random"][k]))
        print("OVERLAP", k, json.dumps(report["volume_comparison"][k]))
        for name, row in rows.items():
            summary = {f: row[f] for f in ("pnl", "trades", "contracts", "worst_dd", "wins",
                                           "best_cycle", "breached", "frozen")}
            print("ROW", k, name, json.dumps(summary))
            if name in ("adaptive_main_base", "single_main_base", "adaptive_raw_base"):
                print("DETAIL", k, name, json.dumps(row))
    for width in (10, 5):
        result = compare(tapes, trials, width)
        report[f"bootstrap_{width}"] = result
        print("PAIRED", width, json.dumps(result["paired_ranges"]))
    return report, audit


def main():
    report, audit = run(panel(download(), with_volume=True))
    Path("var").mkdir(exist_ok=True)
    Path("var/vwap_study.json").write_text(json.dumps(report, indent=2, allow_nan=False))
    path = Path("var/vwap_trades.csv")
    with path.open("w", newline="", encoding="utf-8") as stream:
        if audit:
            writer = csv.DictWriter(stream, fieldnames=audit[0].keys(), lineterminator="\n")
            writer.writeheader()
            writer.writerows(audit)
    for line in path.read_text().splitlines():
        print("FILL", line)


if __name__ == "__main__":
    main()
