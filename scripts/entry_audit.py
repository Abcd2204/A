"""Offline reconciliation of saved entry forecasts and decisions. No model fitting."""
import csv
from datetime import date
import json
from pathlib import Path


def read(name):
    with (Path("experiments") / name).open(encoding="utf8", newline="") as stream:
        return list(csv.DictReader(stream))


def review(rows, original, summary):
    days = [date.fromisoformat(r["day"]) for r in rows]
    if days != sorted(set(days)) or any(d.year == 2024 for d in days):
        raise ValueError("Sealed, duplicate or unsorted record")
    counts = {}
    for i, (r, old) in enumerate(zip(rows, original, strict=True)):
        if (r["day"], r["time"], r["old_qty"], r["old_net"]) != (
                old["day"], old["decision_et"], old["qty"], old["net"]):
            raise ValueError("Original ledger mismatch")
        key = next(k for k in summary["primary"] if k[:4] == r["day"][:4])
        stats = counts.setdefault(key, {"trades": 0, "contracts": 0, "pnl": 0.,
                                       "expected": 0., "expected_wins": 0., "wins": 0,
                                       "no_model_old_net": 0., "new_entry_net": 0.,
                                       "squared_error": 0., "predictions": 0})
        qty, net = int(r["qty"]), float(r["net"])
        if bool(qty) != (r["status"] == "fill") or (not qty and net):
            raise ValueError("Inconsistent fill")
        if not r["p_win"]:
            if qty:
                raise ValueError("No model available for trade")
            stats["no_model_old_net"] += float(r["old_net"])
            continue
        last = date.fromisoformat(r["train_through"])
        if (last.year != days[i].year or last >= days[i] or (i and last == days[i-1])
                or int(r["train_n"]) < 30):
            raise ValueError("Training date or sample size failed")
        p, edge = float(r["p_win"]), float(r["expected_r"])
        outcome = float(r["one_lot_after"])
        stats["predictions"] += 1
        stats["squared_error"] += (p - int(outcome > 0))**2
        if not 0 <= p <= 1 or not 0 <= int(r["votes"]) <= 5:
            raise ValueError("Invalid forecast")
        # Ledger values are rounded. Check sizing and sign away from rounding boundaries.
        risk = 2 * float(r["stop"]) + 4
        budget = float(r["budget"])
        cap = int(r["max_qty"])
        if not (0 <= budget <= 125 and cap*risk <= budget + .00005
                and (cap+1)*risk > budget - .00005):
            raise ValueError("Capacity mismatch")
        if abs(edge) > 1e-8 and qty != (cap if edge > 0 and int(r["votes"]) >= 4 else 0):
            raise ValueError("Signal gate mismatch")
        if qty:
            if qty > cap or net != qty*outcome:
                raise ValueError("Wrong aggregate fill")
            stats["trades"] += 1
            stats["contracts"] += qty
            stats["pnl"] += net
            stats["expected"] += edge * risk * qty
            stats["expected_wins"] += p
            stats["wins"] += int(net > 0)
            if not int(r["old_qty"]):
                stats["new_entry_net"] += net
    for key, s in counts.items():
        history = summary["periods"][key]
        result = history["history"]["meta"]
        if any(s[k] != result[k] for k in ("pnl", "trades", "contracts")):
            raise ValueError("Period mismatch")
        if s["predictions"] != history["quality"]["predictions"]:
            raise ValueError("Coverage mismatch")
        if s["predictions"]:
            brier = s.pop("squared_error") / s["predictions"]
            if abs(brier - history["quality"]["meta"]["brier"]) > 1e-6:
                raise ValueError("Brier mismatch")
            s["brier"] = round(brier, 6)
        for k in ("expected", "expected_wins"):
            s[k] = round(s[k], 4)
    return counts


def saved():
    summary = json.loads(Path("experiments/entries-v1.json").read_text(encoding="utf8"))
    return review(read("entries-v1.csv"), read("breakout-v1.csv"), summary)


if __name__ == "__main__":
    print(json.dumps(saved(), indent=2))
