"""Post hoc, equal-count diagnostic. These subsets never feed trading or selection."""
import csv
from itertools import combinations, product
import json
from math import prod, comb
from pathlib import Path
from statistics import median


def comparison(rows):
    groups, selected = [], []
    for year in ("2023", "2025"):
        original, kept = [], []
        for row in rows:
            if not row["day"].startswith(year):
                continue
            lots, small = int(row["baseline_qty"]), int(row["half_qty"])
            if small not in (0, 1) or small > lots:
                raise ValueError("Expected the one-lot subset of the original entries")
            if lots:
                net = float(row["baseline_net"]) / lots
                original.append(net)
                if small:
                    if float(row["half_net"]) != net:
                        raise ValueError("Changed exit or cost")
                    kept.append(net)
        groups.append(original)
        selected.append(kept)
    sizes = [len(g) for g in groups]
    counts = [len(s) for s in selected]
    n = prod(comb(a, b) for a, b in zip(sizes, counts, strict=True))
    if n > 200_000 or not all(counts):
        raise ValueError("Outside the registered small-sample audit")
    sets = [[sum(combo) for combo in combinations(g, len(s))]
            for g, s in zip(groups, selected, strict=True)]
    values = sorted(a + b for a, b in product(*sets))
    kept = sum(map(sum, selected))
    return {
        "scope": "Post hoc, one contract on fixed entry dates. No account or risk re-sizing.",
        "available": sizes, "chosen": counts, "subsets": n,
        "all_one_lot": sum(map(sum, groups)), "half_budget": kept,
        "half_without_top_win": kept - max(0., *map(max, selected)),
        "median": median(values), "at_least_half": sum(x >= kept for x in values),
        "positive": sum(x > 0 for x in values),
    }


if __name__ == "__main__":
    with Path("experiments/loss-v1.csv").open(encoding="utf8", newline="") as f:
        result = comparison(list(csv.DictReader(f)))
    print(json.dumps(result, indent=2))
