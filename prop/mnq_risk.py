"""Offline integer sizing. No broker or account permissions are inferred."""
from dataclasses import dataclass
from math import floor, isfinite

from prop.cycles import Account, IDLE, Outcome
from prop.micro_proxy import POINT


@dataclass(frozen=True)
class Capacity:
    """Simulated buying power after existing orders. All monetary inputs are USD."""
    available: float
    reserve: float
    margin: float
    remaining_contracts: int

    def __post_init__(self):
        if (not all(isfinite(x) and x >= 0 for x in (self.available, self.reserve, self.margin))
                or self.margin == 0 or type(self.remaining_contracts) is not int
                or self.remaining_contracts < 0):
            raise ValueError("Invalid capacity snapshot")

    @property
    def units(self):
        affordable = floor(max(0., self.available - self.reserve) / self.margin)
        return min(self.remaining_contracts, affordable)


def risk_budget(acct: Account, day):
    """One flat-to-flat order daily. Respect remaining period loss budgets."""
    equity = acct.equity
    week = acct.week_open if day.isocalendar()[:2] == acct.last_week else equity
    month = acct.month_open if (day.year, day.month) == acct.last_month else equity
    return max(0., min(
        acct.budget(day), 125., .005 * equity,
        equity - .985 * week, equity - .97 * month,
        acct.rules.drawdown - (acct.peak - equity) - .01,
    ))


def unit_cost(quantity, multiplier, impact=False):
    # Additional adverse tick per side per extra contract in the impact stress.
    if type(quantity) is not int or quantity < 1 or multiplier not in (1, 2):
        raise ValueError("Invalid order")
    return 4.0 * multiplier + (quantity - 1 if impact else 0)


def size(width, budget, multiplier=1, *, mode="funded", capacity=None, impact=False):
    """Default is fail-closed. Only explicit research modes assume buying power."""
    if (not isfinite(width) or width < 10 or not isfinite(budget)
            or not 0 <= budget <= 125 or multiplier not in (1, 2)):
        raise ValueError("Invalid stop, cost or budget")
    upper = floor(budget / (width * POINT + 4 * multiplier))
    if mode == "funded":
        if capacity is None:
            return 0
        upper = min(upper, capacity.units)
    elif mode in ("single", "legacy"):
        upper = min(upper, 1)
    elif mode != "adaptive":
        raise ValueError("Unknown sizing policy")
    if capacity is not None:
        upper = min(upper, capacity.units)
    for n in range(upper, 0, -1):
        if n * (width * POINT + unit_cost(n, multiplier, impact)) <= budget:
            return n
    return 0


def filled_path(single, requested, filled, extra_per_unit=0.0):
    """Scale every ordered excursion, including unrealized peaks. No retry of residuals."""
    if (type(requested) is not int or type(filled) is not int or not 0 <= filled <= requested
            or not isfinite(extra_per_unit) or extra_per_unit < 0):
        raise ValueError("Invalid fill")
    if not filled:
        return IDLE
    if not single.traded:
        raise ValueError("Cannot multiply an idle path")
    low = (single.low - extra_per_unit) * filled
    return Outcome(
        (single.net - extra_per_unit) * filled,
        max(0., single.high - extra_per_unit) * filled,
        low, max(single.drop * filled, -low),
    )
