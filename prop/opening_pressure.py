"""One long-only pressure hypothesis. The ceiling calculations never feed a decision."""
from dataclasses import dataclass
from math import floor

from prop.micro_proxy import POINT, TICK
from prop.mnq_risk import size
from prop.vwap_reclaim import SLOTS, Ticket, Trigger, price_ticket


@dataclass(frozen=True)
class LateSession:
    # Common interface with the fixed-time branch of prop.vwap_replay.select.
    timed: Ticket | None
    sign: int


def direction(morning):
    if len(morning) != 29:
        raise ValueError("Expected 09:31 through 09:59")
    delta = morning[-1][3] - morning[0][0]
    return int(delta > 0) - int(delta < 0)


def stop_points(window):
    if len(window) != 29:
        raise ValueError("Incomplete stop window")
    span = max(x[1] for x in window) - min(x[2] for x in window)
    return max(10., floor(span / (2 * TICK)) * TICK)


def trigger(bars, slot):
    return Trigger(slot, stop_points(bars[slot-30:slot-1]), None)


def late_session(bars):
    """Input from validated gap-free regular or shortened panels only."""
    if len(bars) == 195:
        return LateSession(None, 0)
    if len(bars) != 375:
        raise ValueError("Unknown session length")
    sign = direction(bars[:29])
    return LateSession(price_ticket(bars, trigger(bars, 330)), sign)


def prepare_late(data):
    if not data or list(data) != sorted(data) or any(day.year == 2024 for day in data):
        raise ValueError("Invalid or sealed sample")
    return {day: late_session(bars) for day, bars in data.items()}


def gate(session, side):
    if side not in (-1, 0, 1):
        raise ValueError("Unknown morning direction")
    if side == 0 or session.sign == side:
        return session
    return LateSession(None, session.sign)


def capacity_bucket(session):
    if session.timed is None:
        return 0
    return size(session.timed.trigger.width, 125., mode="adaptive")


SCENARIOS = {"base": (1, 0), "double": (2, 0), "late": (1, 1), "both": (2, 1)}


def daily_ceiling(bars):
    """Ex post only. All slots are counterfactuals, never simultaneous orders."""
    limits = dict.fromkeys((*SCENARIOS, "single", "close_only", "positive_only",
                            "close_gross", "positive_gross"), 0.)
    positive = direction(bars[:29]) == 1
    for slot in SLOTS:
        if slot + 2 >= len(bars):
            continue
        ticket = price_ticket(bars, trigger(bars, slot))
        for name, (cost, delay) in SCENARIOS.items():
            qty = size(ticket.trigger.width, 125., cost, mode="adaptive")
            entry, path = ticket.fills[cost, delay]
            best = qty * max(0., path.net)
            limits[name] = max(limits[name], best)
            if name != "base" or not qty:
                continue
            limits["single"] = max(limits["single"], path.net)
            if slot == 330:
                # Exit at the last open. Do not inspect the high of the exit bar.
                high = max(bars[-1][0], max(x[1] for x in bars[slot:-1]))
                limits["close_only"] = best
                limits["close_gross"] = (high - entry) * POINT * qty
                if positive:
                    limits["positive_only"] = best
                    limits["positive_gross"] = limits["close_gross"]
    return limits


def ceiling_windows(daily):
    """Incomplete trailing blocks never count towards the six-month target."""
    result = {}
    for name in daily[0]:
        values = [sum(row[name] for row in daily[i:i+10]) for i in range(0, len(daily)-9, 10)]
        result[name] = {"possible": sum(x >= 3000 for x in values), "net_or_gross": values}
    return result
