"""Reproducible regime study. Always run the full replay and all fixed comparisons."""
import csv
import json
from pathlib import Path

import numpy as np
from threadpoolctl import threadpool_limits

from prop.regime_engine import POLICIES, RULES, STRESS, replay, walk_forward
from prop.regime_risk import block_indices
from scripts.cycle_study import HASH, PRIMARY, panel, rolls
from scripts.futures_catalog import download

DRAWS = 5_000
SNAPSHOT = Path("experiments/independent-50k-v1.json")


def check_reference(windows, ref, trial):
    cost, delay = STRESS[trial]
    label = f"recovery_{cost}x" + ("_late" if delay else "")
    for key, row in windows.items():
        prior = ref["results"][label]["windows"][key]
        if any(row[field] != value for field, value in prior.items()):
            raise ValueError(f"Recovery replay changed for {key} {trial}")


def stress_stats(matrix):
    net, dd, cycles, breach, frozen = matrix.T
    survives = breach == 0
    return {
        "one_or_more": int(((cycles >= 1) & survives).sum()),
        "eight_or_more": int(((cycles >= 8) & survives).sum()),
        "ten_or_more": int(((cycles >= 10) & survives).sum()),
        "breach": int(breach.sum()), "freeze": int(frozen.sum()),
        "loss": int((net < 0).sum()),
        "pnl_p05_p50_p95": np.percentile(net, [5, 50, 95]).round(2).tolist(),
        "dd_p95": round(float(np.percentile(dd, 95)), 2),
    }


def paired_ranges(pnl):
    controls = {"router", "router_double"}
    if not controls.issubset(pnl) or len(pnl) <= len(controls):
        raise ValueError("Need controls at both cost levels")
    count = len(pnl) - len(controls)
    pairs = {}
    for key, values in pnl.items():
        if key in controls:
            continue
        control = "router_double" if key.endswith("_double") else "router"
        diff = values - pnl[control]
        tails = [2.5 / count, 2.5, 50, 97.5, 100 - 2.5 / count]
        pairs[key] = np.percentile(diff, tails).round(2).tolist()
    return pairs


def simulate(tapes):
    # Draws are paired across policies and isolated by disjoint period.
    samples = {
        k: block_indices(tapes[k][0], len(tapes[k][0]), 10, DRAWS, 810 + j).tolist()
        for j, k in enumerate(PRIMARY)
    }
    distribution = {}
    pnl = {}
    for name, policy in POLICIES.items():
        if name == "cash":
            continue
        for trial in (("base", "double") if name in ("full", "router") else ("base",)):
            key = name if trial == "base" else name + "_double"
            distribution[key] = {}
            pnl[key] = np.zeros(DRAWS)
            for k in PRIMARY:
                days, tape = tapes[k]
                paths = np.asarray([replay(days, tape, policy, trial, x) for x in samples[k]])
                distribution[key][k] = stress_stats(paths)
                pnl[key] += paths[:, 0]
            print("SIM", key, json.dumps(distribution[key]), flush=True)

    # Conditional descriptive intervals. No forecast refits inside replays.
    pairs = paired_ranges(pnl)
    print("PAIRS", json.dumps(pairs), flush=True)
    return distribution, pairs


def run(data, ref, audit=None):
    if (ref["data_sha256"] != HASH or ref["scenario"]["firm_rules_verified"]
            or ref["scenario"]["nominal_usd"] != RULES.balance
            or ref["scenario"]["target_usd"] != RULES.target
            or ref["scenario"]["trailing_drawdown_usd"] != RULES.drawdown
            or ref["scenario"]["sessions_per_cycle"] != RULES.sessions):
        raise ValueError("Source or assumptions changed")
    cohorts = dict(rolls(data))
    eligible = sorted(set().union(*cohorts.values()))
    books, fits = walk_forward(data, eligible)
    for month, record in fits.items():
        print("FIT", month, json.dumps(record), flush=True)
    tapes = {k: (days, [books[d] for d in days]) for k, days in cohorts.items()}
    history = {}
    for name, policy in POLICIES.items():
        for trial in STRESS if name != "cash" else ("base",):
            results = {}
            for k, (days, tape) in tapes.items():
                record = audit if k in PRIMARY and name == "full" and trial == "base" else None
                results[k] = replay(days, tape, policy, trial, audit=record)
            if name == "recovery":
                check_reference(results, ref, trial)
            key = name + "_" + trial
            history[key] = results
            print("HIST", key, json.dumps(results), flush=True)
    dist, pairs = simulate(tapes)
    return {
        "data_sha256": HASH, "scenario": ref["scenario"], "primary": PRIMARY,
        "paths_per_period": DRAWS, "fits": fits, "history": history,
        "conditional_simulation": dist, "paired_net_vs_router": pairs,
        "status": "Exploratory research only. No trading authorization.",
    }


def main():
    ref = json.loads(SNAPSHOT.read_text())
    data = panel(download())
    with threadpool_limits(limits=1):
        audit = []
        report = run(data, ref, audit)
    Path("var").mkdir(exist_ok=True)
    Path("var/regime_study.json").write_text(json.dumps(report, indent=2, allow_nan=False))
    for key in PRIMARY:
        rows = [r for r in audit if r["period"] == key]
        expected = report["history"]["full_base"][key]
        if len(rows) != expected["trades"] or sum(r["sim_net_usd"] for r in rows) != expected["pnl"]:
            raise ValueError("Audit does not reconcile")
    with Path("var/regime_trades.csv").open("w", newline="", encoding="utf-8") as stream:
        if audit:
            writer = csv.DictWriter(stream, fieldnames=audit[0].keys(), lineterminator="\n")
            writer.writeheader()
            writer.writerows(audit)
    for line in Path("var/regime_trades.csv").read_text().splitlines():
        print("AUDIT", line)


if __name__ == "__main__":
    main()
