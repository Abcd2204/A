"""Research-only, continuous-account target counting. No broker interface."""
from dataclasses import dataclass
from datetime import date
from math import isfinite


@dataclass(frozen=True)
class Scenario:
    balance: float = 50_000
    target: float = 3_000
    drawdown: float = 2_000
    sessions: int = 10

    def __post_init__(self):
        if (not all(isfinite(x) and x > 0 for x in (self.balance, self.target, self.drawdown))
                or self.drawdown >= self.balance or type(self.sessions) is not int or self.sessions < 1):
            raise ValueError("Invalid scenario")


@dataclass(frozen=True)
class Outcome:
    """Intraday flat-to-flat dollar changes, including high, low and largest ordered drop."""
    net: float
    high: float
    low: float
    drop: float
    traded: bool = True

    def __post_init__(self):
        if not all(isfinite(x) for x in (self.net, self.high, self.low, self.drop)):
            raise ValueError("Non-finite trade path")
        if (self.low > min(0, self.net) or self.high < max(0, self.net)
                or self.drop < max(-self.low, self.high - self.net) - 1e-7
                or self.drop > self.high - self.low + 1e-7):
            raise ValueError("Inconsistent trade path")
        if not self.traded and (self.high or self.low):
            raise ValueError("Idle day with price exposure")


IDLE = Outcome(0, 0, 0, 0, False)


class Account:
    """One mark-to-market trailing limit. Never reset losses between windows."""

    def __init__(self, scenario=Scenario()):
        self.rules = scenario
        self.equity = self.peak = self.opening = scenario.balance
        self.worst = 0.0
        self.breached = False
        self.trades = self.days = 0
        self.completed = []
        self.last = None
        self.last_week = self.last_month = None
        self.week_open = self.month_open = self.equity
        self.max_gain = 0.0

    @property
    def earned(self):
        return self.equity - self.opening

    @property
    def wins(self):
        return sum(pnl >= self.rules.target for pnl in self.completed)

    def budget(self, day: date):
        """Only pre-trade information. One attempt per day, no increase after wins."""
        if self.breached or self.earned >= self.rules.target:
            return 0
        if day.isocalendar()[:2] == self.last_week and self.equity <= .985 * self.week_open:
            return 0
        if (day.year, day.month) == self.last_month and self.equity <= .97 * self.month_open:
            return 0
        loss = self.peak - self.equity
        if loss >= .90 * self.rules.drawdown:
            return 0
        fraction = .00125 if loss >= self.rules.drawdown / 2 else .0025
        return min(fraction * min(self.rules.balance, self.equity),
                   self.rules.drawdown - loss)

    def settle(self, day: date, path: Outcome):
        if self.breached or (self.last is not None and day <= self.last):
            raise ValueError("Terminated, duplicate or out of order")
        if self.last_week != day.isocalendar()[:2]:
            self.last_week = day.isocalendar()[:2]
            self.week_open = self.equity
        if self.last_month != (day.year, day.month):
            self.last_month = (day.year, day.month)
            self.month_open = self.equity
        self.last = day
        self.days += 1
        self.trades += int(path.traded)
        self.worst = max(self.worst, self.peak - (self.equity + path.low), path.drop)
        self.peak = max(self.peak, self.equity + path.high)
        self.equity += path.net
        if self.worst >= self.rules.drawdown:
            self.breached = True
            return
        self.max_gain = max(self.max_gain, self.earned)
        if self.days % self.rules.sessions == 0:
            self.completed.append(self.earned)
            self.opening = self.equity

    def report(self):
        return dict(days=self.days, trades=self.trades, completed=len(self.completed),
                    wins=self.wins, breached=self.breached, worst_dd=round(self.worst, 2),
                    frozen=not self.breached and self.peak-self.equity >= .90*self.rules.drawdown,
                    best_cycle=round(max(self.completed), 2) if self.completed else None,
                    peak_cycle_gain=round(self.max_gain, 2),
                    pnl=round(self.equity-self.rules.balance, 2),
                    eight=self.wins >= 8 and not self.breached,
                    ten=self.wins >= 10 and not self.breached)
