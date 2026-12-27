"""Event replay for the versioned VWAP experiment. No external order execution."""
from collections import Counter
from dataclasses import dataclass
from math import sqrt

import numpy as np

from prop.cycles import Account, IDLE
from prop.micro_proxy import POINT, TICK, order_cap
from prop.mnq_risk import filled_path, risk_budget, size, unit_cost


@dataclass(frozen=True)
class Policy:
    mode: str = "adaptive"
    threshold: float = 1.25
    signal: str = "reclaim"
    cost: int = 1
    delay: int = 0
    impact: bool = False
    skip_events: bool = False

    def __post_init__(self):
        if (self.mode not in {"adaptive", "single", "legacy", "funded"}
                or self.signal not in {"cash", "reclaim", "timed", "recovery", "random"}
                or self.cost not in (1, 2) or self.delay not in (0, 1)
                or self.threshold not in (0, 1, 1.25, 1.5)):
            raise ValueError("Unknown experiment")


def select(session, policy, draw=None):
    if policy.signal == "cash":
        return None, "cash"
    if policy.signal in ("recovery", "timed"):
        ticket = getattr(session, policy.signal)
        return (ticket, "ready") if ticket else (None, "no_setup")
    ticket = session.reclaim
    if ticket is None:
        return None, "no_setup"
    if ticket.trigger.relative is None:
        return None, "warmup"
    if policy.signal == "random":
        if draw is None or not 0 <= draw < 1:
            raise ValueError("Expected random draw")
        if draw >= session.random_rate:
            return None, "random"
    elif ticket.trigger.relative < policy.threshold:
        return None, "volume"
    return ticket, "ready"


def adjusted_budget(account, day, risk_scale):
    # Scale the available amount only downward, including remaining loss headroom.
    if type(risk_scale) not in (float, int) or risk_scale not in (0.5, 1.0):
        raise ValueError("Invalid research risk scale")
    return risk_budget(account, day) * risk_scale


def execute(account, day, ticket, policy, capacity=None, *, risk_scale=1.):
    """Fix contracts before consulting any fill or realized path."""
    budget = adjusted_budget(account, day, risk_scale)
    width = ticket.trigger.width
    qty = size(width, budget, policy.cost, mode=policy.mode,
               capacity=capacity, impact=policy.impact)
    if qty == 0:
        if policy.mode == "funded" and capacity is None:
            return IDLE, "unverified", None
        return IDLE, "risk_or_capacity", None
    fee = unit_cost(qty, policy.cost, policy.impact)
    entry, one = ticket.fills[policy.cost, policy.delay]
    if policy.mode == "legacy" and entry + 2 * TICK * policy.cost >= order_cap(account.equity):
        return IDLE, "legacy_cap", None
    # No depth data. Full fills are hypothetical with adverse round-trip costs.
    outcome = filled_path(one, qty, qty, fee - 4 * policy.cost)
    return outcome, "fill", (qty, budget, entry, fee)


def replay(days, tape, policy, events=frozenset(), sample=None, randoms=None, capacities=None,
           *, trace=None, risk_scale=1.):
    if sample is not None and (capacities is not None or policy.skip_events or trace is not None):
        raise ValueError("Calendar-specific policies require an original history")
    acct = Account()
    counts, sizes, audit, changes = Counter(), Counter(), [], []
    if len(days) != len(tape):
        raise ValueError("Missing sessions")
    indices = range(len(days)) if sample is None else sample
    for i, (day, idx) in enumerate(zip(days, indices, strict=True)):
        if policy.skip_events and day in events:
            ticket, status = None, "event"
        else:
            ticket, status = select(tape[idx], policy, None if randoms is None else randoms[i])
        result = IDLE
        if ticket is not None:
            cap = capacities.get(day) if capacities is not None else None
            if capacities is not None and cap is None:
                raise ValueError("Incomplete capacity history")
            result, status, detail = execute(acct, day, ticket, policy, cap,
                                             risk_scale=risk_scale)
            if sample is None and result.traded:
                qty, budget, entry, fee = detail
                trigger = ticket.trigger
                minute = 571 + trigger.slot + policy.delay
                sizes[qty] += 1
                audit.append({
                    "day": str(day), "window": i // 10 + 1,
                    "entry_et": f"{minute//60:02}:{minute%60:02}",
                    "rvol": round(trigger.relative, 4) if trigger.relative is not None else None,
                    "stop_points": trigger.width, "qty": qty, "budget": round(budget, 4),
                    "planned": qty * (POINT * trigger.width + fee),
                    "notional": round(POINT * entry * qty, 2),
                    "leverage": round(POINT * entry * qty / acct.equity, 4),
                    "cost": fee * qty, "net": result.net,
                    "equity": acct.equity + result.net, "event": day in events,
                })
        if sample is None:
            if trace is not None:
                trace[day] = (status, adjusted_budget(acct, day, risk_scale))
            counts[status] += 1
            changes.append(result.net)
        acct.settle(day, result)
        if acct.breached:
            break
    if sample is not None:
        return (acct.equity - acct.rules.balance, acct.worst, acct.wins, acct.breached,
                not acct.breached and acct.peak - acct.equity >= .9 * acct.rules.drawdown)
    changes.extend([0.] * (len(days) - len(changes)))
    report = {
        **acct.report(), "daily": changes, "block_pnl": acct.completed,
        "sizes": dict(sorted(sizes.items())), "counts": dict(counts),
        "costs": sum(x["cost"] for x in audit),
        "contracts": sum(x["qty"] for x in audit),
        "peak_leverage": max((x["leverage"] for x in audit), default=0),
        "news_trades": sum(x["event"] for x in audit),
        "news_net": sum(x["net"] for x in audit if x["event"]),
    }
    if report["pnl"] != sum(changes) or report["trades"] != len(audit):
        raise ValueError("Ledger does not reconcile")
    return report, audit


def metrics(row, audit, days, benchmark):
    """Daily close metrics except for maximum drawdown (intraday). No cash interest."""
    if row["breached"]:
        return {"status": "terminated", "days_until_breach": row["days"]}
    pnl = np.asarray(row["daily"])
    equity = np.r_[50000., 50000. + pnl.cumsum()]
    r = pnl / equity[:-1]
    b = np.asarray(benchmark)
    rb = b / np.r_[50000., 50000. + b.cumsum()[:-1]]
    active = r - rb
    horizon = (days[-1] - days[0]).days + 1
    cagr = (equity[-1]/50000.)**(365.25 / horizon) - 1
    tail = np.sort(-r)[::-1]
    n = len(tail) * .05
    whole = int(n)
    es = (tail[:whole].sum() + (n - whole) * tail[whole]) / n
    gains = pnl[pnl > 0]
    losses = pnl[pnl < 0]
    beta = np.cov(r, rb)[0, 1] / rb.var(ddof=1) if rb.var() > 0 else None
    run = longest = 0
    for close, peak in zip(equity, np.maximum.accumulate(equity)):
        run = run + 1 if close < peak else 0
        longest = max(longest, run)
    close_dd = float(np.max(1 - equity / np.maximum.accumulate(equity)))

    def ratio(num, den):
        return num / den if den else None

    values = dict(
        cumulative=equity[-1] / 50000. - 1, cagr=cagr, annual_mean=r.mean() * 252,
        annual_vol=r.std(ddof=1) * sqrt(252), sharpe=ratio(r.mean()*sqrt(252), r.std(ddof=1)),
        sortino=ratio(r.mean()*sqrt(252), np.sqrt(np.mean(np.minimum(r, 0)**2))),
        close_drawdown=close_dd, calmar_close=ratio(cagr, close_dd), underwater_days=longest,
        unrecovered_days=run, var95=np.quantile(-r, .95), cvar95=es,
        profit_factor=ratio(gains.sum(), -losses.sum()), win_rate=ratio(len(gains), row["trades"]),
        mean_win=gains.mean() if gains.size else None, mean_loss=losses.mean() if losses.size else None,
        expectancy=ratio(pnl.sum(), row["trades"]),
        turnover_proxy=2 * sum(x["notional"] for x in audit) / equity.mean(),
        info_ratio=ratio(active.mean()*sqrt(252), active.std(ddof=1)), beta=beta,
        alpha_annual=(r.mean()-beta*rb.mean())*252 if beta is not None else None,
    )
    if not row["trades"]:
        for name in ("info_ratio", "alpha_annual", "beta"):
            values[name] = None
    return {k: round(float(v), 8) if v is not None else None for k, v in values.items()}
