"""Unlevered notional filter for a one-micro *research proxy* on one-minute NQ bars.

Daily models have no order API. Long only. Bar labels in Eastern local time.
"""
from dataclasses import dataclass
from math import floor, isfinite
from prop.cycles import Outcome

POINT = 2.0
TICK = 0.25


@dataclass(frozen=True)
class Idea:
    entry: float
    bars: tuple
    exit: float
    width: float


def setup(bars, rule, delay=0):
    """Skip one full bar after the observation period, plus optional latency stress."""
    if delay not in (0, 1):
        raise ValueError("Unsupported delay")
    if rule not in {"opening", "pullback", "filtered", "cash", "timed", "fade", "recovery"}:
        raise ValueError("Unknown rule")
    if rule == "cash":
        return None
    initial = bars[:29]
    anchor = initial[0][0]
    last = initial[-1][3]
    high = max(x[1] for x in initial[:14])
    low = min(x[2] for x in initial[:14])
    span = max(x[1] for x in initial) - min(x[2] for x in initial)
    if span <= 0:
        return None
    # Opening strength versus a failed breakdown and recovery above the opening price.
    index = 30 + delay
    if rule == "timed":
        active = True
    elif rule == "opening":
        active = last > high
    elif rule == "pullback":
        active = min(x[2] for x in initial[14:]) < low and last > anchor
    elif rule == "fade":
        # Long after sustained selling into a new low, betting on temporary pressure.
        active = last < low and initial[13][3] < anchor and (anchor - last) / span >= .55
    elif rule == "recovery":
        # Wait for evidence of a rebound following early weakness.
        index = 90 + delay
        later = bars[60:89]
        midpoint = (max(x[1] for x in initial) + min(x[2] for x in initial)) / 2
        active = (last < anchor and later[-1][3] > midpoint
                  and later[-1][3] > bars[59][3])
        span = max(x[1] for x in later) - min(x[2] for x in later)
    else:
        # Demand persistent buying across both halves and avoid wide, noisy ranges.
        active = (last > high and initial[13][3] > anchor and
                  (last-anchor) / span >= .55 and span <= .008 * anchor)
    if not active or span <= 0:
        return None
    # No profit target caps the upside. Place the initial stop at half the observed range.
    width = max(10, floor(.5 * span / TICK) * TICK)
    return Idea(bars[index][0], tuple(bars[index:-1]), bars[-1][0], width)


@dataclass(frozen=True)
class FailureExit:
    level: float
    closes: int = 2
    extra_delay: int = 0

    def __post_init__(self):
        if (not isfinite(self.level) or self.level <= 0
                or type(self.closes) is not int or self.closes not in (1, 2, 3)
                or type(self.extra_delay) is not int or self.extra_delay not in (0, 1)):
            raise ValueError("Invalid failure exit")


def path(idea, multiplier=1, *, failure=None, audit=None):
    """Stops always remain active. A discretionary exit uses a later opening print."""
    if multiplier not in (1, 2):
        raise ValueError("Unsupported cost test")
    entry = idea.entry
    # $2 round-trip fees plus 2 adverse ticks on both legs at base settings.
    costs = multiplier * (2 + 4 * TICK * POINT)
    stop = entry - idea.width
    best, worst, drop = 0., -costs, costs
    fill = idea.exit
    reason, end = "time", len(idea.bars)
    streak, pending, confirmed = 0, None, None
    for i, (op, hi, lo, close) in enumerate(idea.bars):
        if op <= stop or i == pending:
            reason = "gap" if op <= stop else "failure"
            fill, end = op, i
            break
        # Ambiguous bar order: include the high before the low for drawdown,
        # but do not move a stop using a high from the same bar.
        best = max(best, (hi-entry)*POINT-costs)
        trough = (max(lo,stop)-entry)*POINT-costs
        worst = min(worst, trough)
        drop = max(drop, best-trough)
        if lo <= stop:
            fill, end, reason = stop, i, "stop"
            break
        if failure is not None and pending is None:
            streak = streak + 1 if close < failure.level else 0
            if streak == failure.closes:
                confirmed = i
                pending = i + 2 + failure.extra_delay
        # Lock in part of an extended move from the next bar onward.
        if i >= 14 and close >= entry + 2*idea.width:
            stop = max(stop, min(x[2] for x in idea.bars[i-14:i+1]))
    if audit is not None:
        if reason == "time" and fill <= stop:
            reason = "gap"
        audit.update(exit_bar=end, exit_price=fill, reason=reason, confirmation_bar=confirmed)
    pnl = (fill-entry)*POINT-costs
    return Outcome(pnl, max(pnl,best), min(worst,pnl), max(drop,best-pnl))


def order_cap(equity):
    """Standing limit set from prior settled equity, before the next open."""
    return floor(.95 * equity / POINT / TICK) * TICK


def allowed(idea, equity, budget, multiplier):
    """IOC proxy, only an opening print strictly through the preset limit after friction."""
    if not idea or not all(isfinite(x) and x > 0 for x in
                           (equity,budget,idea.width,idea.entry)):
        return False
    return (idea.entry + 2 * TICK * multiplier < order_cap(equity)
            and idea.width * POINT + 4 * multiplier <= budget)
