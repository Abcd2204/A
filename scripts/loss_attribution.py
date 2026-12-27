"""Trade-level attribution is separate from every executable historical replay."""
from collections import Counter

from prop.mnq_risk import size
from scripts.breakout_diagnostics import clock


def totals(row, trades):
    net = [t["net"] for t in trades]
    risk = sum(t["planned"] for t in trades)
    return {
        "pnl": row["pnl"], "worst_dd": row["worst_dd"], "breached": row["breached"],
        "cycles": row["wins"], "best_cycle": row["best_cycle"],
        "trades": row["trades"], "contracts": row["contracts"], "costs": row["costs"],
        "peak_leverage": row["peak_leverage"],
        "turnover_usd": sum(2 * t["notional"] for t in trades),
        "planned": risk, "gains": sum(n for n in net if n > 0),
        "losses": -sum(n for n in net if n < 0),
        "worst_loss": -min([0.] + net), "profitable": sum(n > 0 for n in net),
        "per_contract": round(sum(net)/row["contracts"], 5) if net else None,
        "per_risk": round(sum(net)/risk, 6) if risk else None,
    }


def comparisons(days, book, diagnostics, ledger, trace):
    """Fixed entries never feed the independent account simulations."""
    indexed = {name: {r["day"]: r for r in rows} for name, rows in ledger.items()}
    for day in days:
        base = indexed["baseline"].get(str(day))
        if not any(str(day) in x for x in indexed.values()):
            continue
        session = book[day][0]
        t = session.evidence.trigger
        before, after = diagnostics[day][0], diagnostics[day][2]
        first = before["first"]
        confirmation = after["confirmation_bar"]
        n = base["qty"] if base else 0
        budget = trace[day][1] if day in trace else 0.
        half = min(n, size(t.width, budget / 2, mode="adaptive"))
        original = session.reclaim.fills[1, 0][1].net
        guarded = book[day][2].reclaim.fills[1, 0][1].net
        if n and (base["entry_et"] != clock(first) or n * original != base["net"]):
            raise ValueError("Unmatched original entry")
        record = {
            "day": str(day), "entry_et": clock(first), "prior_high": session.evidence.prior_high,
            "stop_points": t.width, "baseline_exit": clock(first + before["exit_bar"]),
            "baseline_reason": before["reason"],
            "confirmed": clock(first + confirmation) if confirmation is not None else None,
            "guard_exit": clock(first + after["exit_bar"]), "guard_reason": after["reason"],
            "fixed_exit_net": n * guarded, "fixed_half_qty": half,
            "fixed_half_net": half * original, "fixed_combined_net": half * guarded,
        }
        for name, entries in indexed.items():
            actual = entries.get(str(day), {})
            qty, net = actual.get("qty", 0), actual.get("net", 0.)
            unit = guarded if name in ("exit", "combined") else original
            if net != qty * unit:
                raise ValueError("Execution difference outside of quantity or exit")
            record[name + "_qty"] = qty
            record[name + "_net"] = net
        yield record


def attribution(records):
    orig = [r for r in records if r["baseline_qty"]]
    losers = [r for r in orig if r["baseline_net"] < 0]
    winners = [r for r in orig if r["baseline_net"] > 0]
    return {
        "original_trades": len(orig),
        "original_losses": sum(r["baseline_net"] for r in losers),
        "original_gains": sum(r["baseline_net"] for r in winners),
        "same_losers_after": sum(r["fixed_exit_net"] for r in losers),
        "same_winners_after": sum(r["fixed_exit_net"] for r in winners),
        "reasons_on_original": dict(Counter(r["guard_reason"] for r in orig)),
        "fixed_exit": sum(r["fixed_exit_net"] for r in orig),
        "fixed_half": sum(r["fixed_half_net"] for r in orig),
        "fixed_combined": sum(r["fixed_combined_net"] for r in orig),
        "fixed_half_trades": sum(r["fixed_half_qty"] > 0 for r in orig),
        "improved": sum(r["fixed_exit_net"] > r["baseline_net"] for r in orig),
        "worsened": sum(r["fixed_exit_net"] < r["baseline_net"] for r in orig),
        "new_fill_days": sum(not r["baseline_qty"] and r["exit_qty"] > 0 for r in records),
        "new_fills_net": sum(r["exit_net"] for r in records if not r["baseline_qty"]),
        "sizing_delta": sum(r["exit_net"] - r["fixed_exit_net"] for r in orig),
    }
