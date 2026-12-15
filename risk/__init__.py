"""Independent, deterministic pre-trade checks shared by replay and paper orders."""

from dataclasses import dataclass, field
from datetime import datetime, timedelta
from decimal import Decimal, ROUND_DOWN
from math import isfinite
from zoneinfo import ZoneInfo

NY = ZoneInfo("America/New_York")


@dataclass(frozen=True)
class Limits:
    max_position: float = 0.25
    max_portfolio: float = 0.95
    max_order: float = 0.25
    risk_per_trade: float = 0.0025
    daily_loss: float = 0.005
    weekly_loss: float = 0.015
    monthly_loss: float = 0.03
    reduce: float = 0.05
    pause: float = 0.07
    emergency: float = 0.10
    max_per_minute: int = 20
    max_spread_bps: float = 30
    max_age_seconds: float = 30
    allow_overnight: bool = True

    def __post_init__(self):
        ratios = (
            self.max_position,
            self.max_portfolio,
            self.max_order,
            self.risk_per_trade,
            self.daily_loss,
            self.weekly_loss,
            self.monthly_loss,
        )
        if (
            not all(0 < r <= 1 for r in ratios)
            or not 0 < self.reduce < self.pause < self.emergency <= 1
        ):
            raise ValueError("invalid risk limits")
        if (
            type(self.max_per_minute) is not int
            or self.max_per_minute < 1
            or type(self.allow_overnight) is not bool
            or not all(isfinite(r) and r > 0 for r in (self.max_spread_bps, self.max_age_seconds))
        ):
            raise ValueError("invalid order safeguards")


@dataclass
class RiskEngine:
    initial: float
    limits: Limits = field(default_factory=Limits)
    halted: bool = False
    peak: float = field(init=False)
    equity: float = field(init=False)
    at: datetime | None = None
    bases: dict = field(default_factory=dict)
    recent: list = field(default_factory=list)
    ids: set = field(default_factory=set)

    def __post_init__(self):
        if not isfinite(self.initial) or self.initial <= 0:
            raise ValueError("positive initial equity required")
        self.peak = self.equity = self.initial

    def stop(self) -> None:
        self.halted = True

    @property
    def drawdown(self) -> float:
        return max(0.0, (self.peak - self.equity) / self.peak)

    @property
    def losses(self) -> dict[str, float]:
        return {
            k: max(0.0, (base - self.equity) / base) if base else 1.0
            for k, (_, base) in self.bases.items()
        }

    def mark(self, at: datetime, equity: float) -> str:
        if (
            at.utcoffset() is None
            or (self.at and at < self.at)
            or not isfinite(equity)
            or equity < 0
        ):
            self.stop()
            raise ValueError("invalid timestamp or equity")
        d = at.astimezone(NY).date()
        for name, period in (
            ("daily_loss", str(d)),
            ("weekly_loss", str(d.isocalendar()[:2])),
            ("monthly_loss", str(d)[:7]),
        ):
            if self.bases.get(name, (None,))[0] != period:
                # Carry the prior mark across boundaries so opening gaps consume budget.
                self.bases[name] = (period, self.equity)
        self.at, self.equity, self.peak = at, equity, max(self.peak, equity)
        if self.halted or self.drawdown >= self.limits.emergency:
            self.stop()
            return "emergency"
        if self.drawdown >= self.limits.pause or any(
            loss >= getattr(self.limits, key) for key, loss in self.losses.items()
        ):
            return "pause"
        return "reduce" if self.drawdown >= self.limits.reduce else "normal"

    def check(
        self,
        symbol: str,
        shares: float,
        price: float,
        at: datetime,
        cash: float,
        equity: float,
        exposure: float,
        position: float,
        *,
        pending: float = 0,
        spread_bps: float = 0,
        age_seconds: float = 0,
        stop_pct: float = 0.02,
        overnight: bool = True,
        client_id: str | None = None,
    ) -> tuple[float, str]:
        """All monetary values in USD. cash excludes reserves, pending is gross buy notional.

        Negative shares request a reduction. Caller must exclude shares reserved for sale.
        Supplying an ID enables request deduplication. Each allowance consumes frequency.
        """
        state = self.mark(at, equity)
        lim = self.limits
        if (
            not symbol
            or not all(
                isfinite(v)
                for v in (
                    shares,
                    price,
                    cash,
                    exposure,
                    position,
                    pending,
                    spread_bps,
                    age_seconds,
                    stop_pct,
                )
            )
            or price <= 0
            or shares == 0
            or min(position, exposure, pending, spread_bps, age_seconds) < 0
            or not 0 < stop_pct <= 1
        ):
            return 0, "invalid"
        if client_id is not None and (not client_id or client_id in self.ids):
            return 0, "duplicate"
        if age_seconds > lim.max_age_seconds:
            return 0, "stale"
        if spread_bps > lim.max_spread_bps:
            return 0, "spread"
        self.recent = [t for t in self.recent if t > at - timedelta(minutes=1)]
        if len(self.recent) >= lim.max_per_minute:
            return 0, "frequency"
        cap = lim.max_order * equity / price
        if shares < 0:
            allowed = min(-shares, position, cap)
        else:
            if state in ("emergency", "pause"):
                return 0, state
            if overnight and not lim.allow_overnight:
                return 0, "overnight"
            budget = equity * lim.risk_per_trade * (0.5 if state == "reduce" else 1)
            allowed = min(
                shares,
                cap,
                cash / price,
                budget / (price * stop_pct),
                (lim.max_portfolio * equity - exposure - pending) / price,
                (lim.max_position * equity - pending) / price - position,
            )
        if allowed < 0.000001:
            return 0, "capacity"
        qty = float(Decimal(str(allowed)).quantize(Decimal("0.000001"), rounding=ROUND_DOWN))
        if client_id is not None:
            self.ids.add(client_id)
        self.recent.append(at)
        return (qty if shares > 0 else -qty), ("capped" if qty < abs(shares) else "allowed")
