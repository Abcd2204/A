"""Research-only ten-session screen. Never deploys, sends orders, or purchases anything."""
import csv
import hashlib
import io
import json
import random
from collections import Counter
from datetime import date
from pathlib import Path
from math import isfinite

import pandas as pd

from data.validation import calendar, sessions
from prop.cycles import Account, IDLE, Scenario
from prop.micro_proxy import setup, path, allowed, POINT
from scripts.futures_catalog import download

HASH = "1577e60a7feab411e49da7a56c7052a64738cd1757cfd60aa11fd783ff43b60b"
RULES = ("cash", "opening", "pullback", "filtered", "timed", "fade", "recovery")
PERIODS = [(2023, 12), (2025, 11)]


GAPS = {"2023-04-05": 102, "2025-08-29": 2}
PRIMARY = ("2023-07", "2025-01")


def panel(raw, *, with_volume=False):
    """Read pinned sessions. Preserve the original OHLC layout by default."""
    if hashlib.sha256(raw).hexdigest() != HASH:
        raise ValueError("Source revised. Review before research.")
    expected = {}
    for year, months in PERIODS:
        for stamp in sessions(f"{year}-01-01", (f"{year}-12-31" if months == 12 else f"{year}-11-30")):
            closing = calendar().session_close(stamp).tz_convert("America/New_York")
            expected[stamp.date()] = closing.hour * 60 + closing.minute - 15
    grouped = {d: {} for d in expected}
    stream = csv.reader(io.TextIOWrapper(io.BytesIO(raw), encoding="utf-8-sig"))
    if next(stream)[:6] != ["timestamp ET", "open", "high", "low", "close", "volume"]:
        raise ValueError("Unexpected layout")
    for row in stream:
        day, clock = row[0].split()
        if not day.endswith(("/2023", "/2025")):
            continue
        month, number, year = map(int, day.split("/"))
        d = date(year, month, number)
        if d not in expected:
            continue
        hour, minute = map(int, clock.split(":"))
        t = hour * 60 + minute
        if not 571 <= t <= expected[d]:
            continue
        if t in grouped[d]:
            raise ValueError(f"Duplicate minute {d} {t}")
        op, hi, lo, close, vol = (float(x.replace(",", "")) for x in row[1:6])
        items = (op, hi, lo, close)
        if (not all(isfinite(v) and v > 0 for v in items) or not isfinite(vol)
                or vol <= 0 or min(op,close)<lo or max(op,close)>hi):
            raise ValueError(f"Invalid observation {d} {t}")
        grouped[d][t] = (*items, vol) if with_volume else items
    gaps = {str(d):expected[d]-570-len(grouped[d]) for d in expected
            if len(grouped[d]) != expected[d]-570}
    print("COVERAGE",len(expected),len(gaps),json.dumps(list(gaps.items())[:10]))
    if gaps != GAPS:
        raise ValueError("Unexpected gaps. Inspect input before proceeding")
    return {d:tuple(rows[t] for t in range(571,expected[d]+1))
            for d,rows in grouped.items() if str(d) not in gaps}


def rolls(dates):
    for year, months in PERIODS:
        for m in range(1, months-4):
            start = pd.Timestamp(year, m, 1)
            end = start + pd.DateOffset(months=6)
            days = [d for d in dates if start.date() <= d < end.date()]
            # Exclude the entire cohort containing a missing minute, even if it was idle.
            if any(start.date() <= date.fromisoformat(d) < end.date() for d in GAPS):
                continue
            if len(days) < 110:
                raise ValueError("Insufficient sample")
            yield start.strftime("%Y-%m"), days


def evaluate(trades, dates, rules, cost, source=None):
    acct = Account(rules)
    for day, sample in zip(dates, dates if source is None else source, strict=True):
        idea, result = trades[sample]
        decision = allowed(idea, acct.equity, acct.budget(day), cost)
        acct.settle(day, result if decision else IDLE)
        if acct.breached:
            break
    return {**acct.report(), "block_pnl": acct.completed}


def ceiling(data, cohorts, rules):
    """Ex post bound only. Never used in setup, sizing or execution."""
    swings, at_entry = {}, {}
    for d, bars in data.items():
        minimum, swing = float("inf"), 0.
        for _, hi, lo, _ in bars:
            minimum = min(minimum, lo)
            swing = max(swing, hi - minimum)
        swings[d] = swing * POINT
        # Even with perfect hindsight, one trade starting at any tested entry time
        # cannot capture more than the highest subsequent mark minus its entry.
        at_entry[d] = max(
            (max(x[1] for x in bars[i:]) - bars[i][0]) * POINT
            for i in (30, 31, 90, 91) if i < len(bars)
        ) if len(bars) > 91 else swings[d]
    result = {}
    n = rules.sessions
    for t, days in cohorts:
        gross = [sum(swings[d] for d in days[i:i+n]) for i in range(0, len(days)-n+1, n)]
        timed = [sum(at_entry[d] for d in days[i:i+n]) for i in range(0, len(days)-n+1, n)]
        result[t] = dict(windows=len(gross), possible=sum(g >= rules.target for g in gross),
                         largest=round(max(gross), 2),
                         timed_possible=sum(g >= rules.target for g in timed),
                         timed_maximum=round(max(timed), 2))
    return result


def study(data, rules):
    cohorts = list(rolls(data))
    out = {"gross_ceiling":ceiling(data, cohorts, rules)}
    print("CEILING", json.dumps(out["gross_ceiling"]))
    eligible = set().union(*(set(days) for _, days in cohorts))
    for name in RULES:
        trials = [(1, 0)] if name == "cash" else [(1, 0), (2, 0), (1, 1)]
        for cost, delay in trials:
            ideas = {d: setup(bars, name, delay) for d, bars in data.items() if d in eligible}
            trades = {d: (idea, path(idea, cost) if idea else IDLE) for d, idea in ideas.items()}
            windows = {t:evaluate(trades, dates, rules, cost) for t,dates in cohorts}
            label = f"{name}_{cost}x" + ("_late" if delay else "")
            rec = list(windows.values())
            main = [windows[t] for t in PRIMARY]
            stats = dict(cohorts=len(rec),wins8=sum(a["eight"] for a in rec),
                         wins10=sum(a["ten"] for a in rec),breaches=sum(a["breached"] for a in rec),
                         freezes=sum(a["frozen"] for a in rec),
                         most_cycles=max(a["wins"] for a in rec),
                         best_window=max((a["best_cycle"] for a in rec if a["best_cycle"] is not None), default=None),
                         disjoint_cycles=sum(a["completed"] for a in main),
                         disjoint_wins=sum(a["wins"] for a in main),
                         disjoint_dd=[a["worst_dd"] for a in main],
                         high_gain=max(a["peak_cycle_gain"] for a in rec),
                         largest_dd=max(a["worst_dd"] for a in rec),
                         disjoint_pnl=[a["pnl"] for a in main],
                         disjoint_trades=[a["trades"] for a in main])
            print("RESULT", label, json.dumps(stats))
            out[label]=dict(summary=stats,windows=windows)
            print("WINDOWS", label, json.dumps(windows))
            if cost == 1 and not delay and name != "cash":
                out[label]["resampling"]=simulate(trades,dict(cohorts)[PRIMARY[0]],rules)
                print("BLOCKS", label, json.dumps(out[label]["resampling"]))
    return out


def simulate(trades,dates,rules):
    # Resample whole market days in consecutive blocks. Never join years inside a block.
    short = list(trades)
    pool = [short[i:i+10] for i in range(len(short)-9) if short[i].year==short[i+9].year]
    rng = random.Random(42)
    dist = Counter()
    net = []
    hits = Counter()
    for _ in range(1000):
        source = []
        while len(source)<len(dates):
            source.extend(rng.choice(pool))
        row = evaluate(trades,dates,rules,1,source[:len(dates)])
        key = "breach" if row["breached"] else str(row["wins"])
        dist[key] += 1
        for field in ("eight", "ten", "frozen", "breached"):
            hits[field] += int(row[field])
        if not row["breached"]:
            net.append(row["pnl"])
    net.sort()
    return {"counts": dict(sorted(dist.items())), "events": dict(hits),
            "surviving_pnl_p05_p50_p95": [net[int(q*(len(net)-1))] for q in (.05, .5, .95)]
            if net else []}


def main():
    config = json.loads(Path("config/prop/independent-50k-v1.json").read_text())
    rules = Scenario(config["nominal_usd"],config["target_usd"],
                     config["trailing_drawdown_usd"],config["sessions_per_cycle"])
    if (rules != Scenario() or config["firm_rules_verified"] or config["months"] != 6
            or config["cycles_required"] != [8, 10]):
        raise ValueError("Only the independent research scenario is supported")
    frame = panel(download())
    report = {"scenario":config,"data_sha256":HASH,"excluded_gaps":GAPS,"primary":PRIMARY,"source":"CC0 NQ prices, MNQ sizing proxy",
              "results":study(frame,rules),"verdict":"NO VALIDATED EDGE"}
    Path("var").mkdir(exist_ok=True)
    Path("var/cycles.json").write_text(json.dumps(report,indent=2)+"\n")


if __name__=="__main__":
    main()
