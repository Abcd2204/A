"""Read-only diagnostics for the first-break screen. Never called to choose a trade."""
from collections import defaultdict

import numpy as np

from prop.breakout import Candidate, grid
from prop.mnq_risk import size
from prop.opening_pressure import ceiling_windows
from prop.vwap_replay import Policy, replay
from scripts.audit_pressure import net_envelope


def clock(slot):
    hour, minute = divmod(571 + slot, 60)
    return f"{hour:02}:{minute:02}"


def decisions(days, tape, trace, fills):
    by_day = {t["day"]: t for t in fills}
    if len(by_day) != len(fills):
        raise ValueError("Duplicate fills")
    for day, candidate in zip(days, tape, strict=True):
        status, budget = trace.get(day, ("terminated", 0.))
        trade = by_day.get(str(day), {})
        if (status == "fill") != bool(trade):
            raise ValueError("Explanation diverged from replay")
        s = candidate.evidence if day in trace else None
        rel = s.trigger.relative if s else None
        yield {
            "day": str(day), "status": status,
            "decision_et": clock(s.trigger.slot - 2) if s else None,
            "close": s.close if s else None, "prior_high": s.prior_high if s else None,
            "volume_5m": s.volume if s else None, "median_20": s.baseline if s else None,
            "history_n": s.prior_days if s else None,
            "rvol": round(rel, 6) if rel is not None else None,
            "stop_points": s.trigger.width if s else None, "budget": round(budget, 4),
            "entry_et": trade.get("entry_et"), "qty": trade.get("qty", 0),
            "planned": trade.get("planned", 0.), "cost": trade.get("cost", 0.),
            "net": trade.get("net", 0.),
        }


def matched(days, tape, draws=1000, *, chosen=None):
    """Retrospective only. Match time and full-budget capacity on the supplied tape."""
    if chosen is not None and len(chosen) != len(tape):
        raise ValueError("Unaligned acceptance mask")
    groups = defaultdict(list)
    for i, c in enumerate(tape):
        t = c.evidence.trigger if c.evidence else None
        if t and t.relative is not None:
            q = size(t.width, 125., mode="adaptive")
            if q:
                groups[(571 + t.slot) // 60, q].append(i)
    plan = []
    for indices in groups.values():
        n = sum((tape[i].evidence.trigger.relative >= 1.25 if chosen is None else chosen[i])
                for i in indices)
        if n:
            plan.append((indices, n))
    if not plan:
        return {"status": "no eligible signals"}
    blank = [Candidate(None, None)] * len(days)
    rng = np.random.default_rng(713)
    results = []
    for _ in range(draws):
        picked = blank.copy()
        for indices, n in plan:
            for i in rng.choice(indices, n, replace=False):
                picked[i] = tape[i]
        row, _ = replay(days, picked, Policy(threshold=0.))
        results.append((row["pnl"], row["trades"], row["contracts"]))
    return {"draws": draws, "matched_candidates": sum(n for _, n in plan),
            "forced_picks": sum(n for group, n in plan if len(group) == n),
            "distinct_pnl": len({x[0] for x in results}),
            "pnl_trades_contracts": np.percentile(results, [2.5, 50, 97.5], axis=0).round(2).tolist()}


def labels(days, tape, data):
    """One-lot counterfactuals, never executable trades or predictions."""
    groups = {"confirmed": [], "below": []}
    for day, item in zip(days, tape, strict=True):
        t = item.evidence.trigger if item.evidence else None
        if not t or t.relative is None or not size(t.width, 125., mode="single"):
            continue
        prices = data[day]
        start = prices[t.slot][0]
        group = "confirmed" if t.relative >= 1.25 else "below"
        groups[group].append([(prices[t.slot+h][0] - start)*2 - 4 for h in (5, 15, 30)])
    return {k: {"n": len(v), "mean_5_15_30": np.mean(v, axis=0).round(2).tolist() if v else None}
            for k, v in groups.items()}


def envelope(bars, candidate):
    prices = tuple(b[:4] for b in bars)
    bounds = net_envelope(prices, slots=grid(len(bars)))
    bounds["hourly"] = net_envelope(prices)["base"]
    bounds["breakout"] = bounds["confirmed"] = 0.
    if candidate.reclaim:
        t = candidate.reclaim.trigger
        if t.relative is not None:
            net = candidate.reclaim.fills[1, 0][1].net
            bounds["breakout"] = max(0., net * size(t.width, 125., mode="adaptive"))
            if t.relative >= 1.25:
                bounds["confirmed"] = bounds["breakout"]
    if max(bounds["hourly"], bounds["breakout"]) > bounds["base"]:
        raise ValueError("Larger opportunity set cannot have lower ceiling")
    return bounds


def limits(data, book, cohorts):
    daily = {d: envelope(data[d], book[d][5]) for d in data}
    return {k: ceiling_windows([daily[d] for d in days]) for k, days in cohorts.items()}
