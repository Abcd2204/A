"""Event-driven daily replay of unadjusted US equity bars with target-weight intents."""

from collections import defaultdict
from dataclasses import dataclass, field
from functools import lru_cache
from math import floor, isfinite

import numpy as np
import pandas as pd
from pandas.tseries.holiday import USFederalHolidayCalendar

from data import validate
from data.validation import calendar
from risk import Limits, RiskEngine


@dataclass(frozen=True)
class ExecutionCosts:
    """Optional costs beyond the one-way spread and slippage assumption."""

    commission_per_share: float = 0
    sale_fee_per_share: float = 0
    sale_fee_bps: float = 0

    def __post_init__(self):
        if any(not isfinite(v) or v < 0 for v in vars(self).values()):
            raise ValueError("invalid fees")


@dataclass
class ReplayResult:
    daily: pd.DataFrame
    trades: list[dict]
    positions: dict[str, float]
    orders: list[dict]
    average_weights: dict[str, float] = field(default_factory=dict)


@lru_cache(maxsize=1)
def _settlement_days():
    holidays = USFederalHolidayCalendar().holidays("1990-01-01", "2040-12-31")
    return calendar().sessions.difference(holidays)


def settlement_date(traded):
    # US listed equity regular-way settlement. Count only trading AND bank days.
    lag = (
        1
        if traded >= pd.Timestamp("2024-05-28")
        else (2 if traded >= pd.Timestamp("2017-09-05") else 3)
    )
    days = _settlement_days()
    index = days.searchsorted(traded, side="right") + lag - 1
    return days[index] if index < len(days) else pd.Timestamp.max


@dataclass
class _Book:
    cash: float
    qty: np.ndarray
    basis: np.ndarray
    receivables: dict = field(default_factory=lambda: defaultdict(float))
    costs: float = 0
    realized: float = 0

    def release(self, day):
        for when in list(self.receivables):
            if when <= day:
                self.cash += self.receivables.pop(when)

    def accrue(self, due, amount):
        self.receivables[due] += amount
        self.realized += amount

    def mark(self, marks):
        exposure = float(self.qty @ marks)
        return self.cash + sum(self.receivables.values()) + exposure, exposure

    def fill(self, day, j, shares, unit_price, cost):
        """Unit price includes fees. Basis is the USD total carried, not per-share."""
        self.costs += cost
        pnl = None
        if shares > 0:
            debit = shares * unit_price
            if debit > self.cash + 1e-8:
                raise ArithmeticError("insufficient settled cash")
            self.cash = max(0.0, self.cash - debit)
            self.basis[j] += debit
        else:
            if -shares > self.qty[j] + 1e-12:
                raise ArithmeticError("short sale")
            sold_basis = float(self.basis[j] * (-shares / self.qty[j]))
            credit = -shares * unit_price
            self.receivables[settlement_date(day)] += credit
            pnl = credit - sold_basis
            self.realized += pnl
            self.basis[j] -= sold_basis
        self.qty[j] += shares
        # Decimal lots represented in binary can leave spurious residual positions.
        if abs(self.qty[j] - round(self.qty[j], 6)) < 1e-12:
            self.qty[j] = round(self.qty[j], 6)
        return pnl


@dataclass
class _Intent:
    asof: str
    target: np.ndarray
    limit: np.ndarray
    emergency: bool = False


def _align(frame, dates, symbols):
    if not isinstance(frame, pd.DataFrame) or (
        not isinstance(frame.index, pd.DatetimeIndex)
        or not frame.index.is_unique
        or not frame.index.is_monotonic_increasing
        or not frame.index.isin(dates).all()
        or not frame.columns.is_unique
        or not frame.columns.isin(symbols).all()
    ):
        raise ValueError("misaligned signals")
    return frame.reindex(index=dates, columns=symbols).to_numpy(dtype=float)


def _targets(weights, dates, symbols):
    """Multiple sleeves can share one account. Combine only causal, bounded signals."""
    if isinstance(weights, dict):
        if not weights:
            raise ValueError("empty strategy set")
        sleeves = [_targets(frame, dates, symbols) for frame in weights.values()]
        active = np.any([np.isfinite(s) for s in sleeves], axis=0)
        aggregate = np.mean([pd.DataFrame(s).ffill().fillna(0).values for s in sleeves], axis=0)
        return np.where(active, aggregate, np.nan)
    targets = _align(weights, dates, symbols)
    if (
        np.any(targets < 0)
        or np.any(np.isinf(targets))
        or np.any(pd.DataFrame(targets).ffill().sum(axis=1).values > 1 + 1e-9)
    ):
        raise ValueError("short or leveraged target")
    return targets


def _shares(value, fractional):
    if not fractional:
        return float(floor(abs(value)))
    scaled = abs(value) * 1e6
    # Avoid a second truncation of six-decimal lots on full liquidation.
    if abs(scaled - round(scaled)) < 1e-8:
        return abs(float(round(value, 6)))
    return floor(scaled) / 1e6


def replay(
    df: pd.DataFrame,
    weights: pd.DataFrame | dict[str, pd.DataFrame],
    capital: float,
    cost_bps: float = 10,
    latency: int = 1,
    *,
    fees: ExecutionCosts = ExecutionCosts(),
    limits: Limits = Limits(),
    participation: float = 0.001,
    fractional: bool = True,
    stop_pct: float = 0.02,
    observed_spread_bps: float = 0,
    limit_prices: pd.DataFrame | None = None,
) -> ReplayResult:
    """Schedule targets at session close, then independently risk-check at a later open.

    A NaN target holds that security. A zero exits. A dict combines equal-budget
    strategy sleeves in one portfolio and nets conflicting intents before trading.
    """
    if (
        type(latency) is not int
        or latency < 1
        or not 0 <= cost_bps < 10_000
        or not isfinite(observed_spread_bps)
        or observed_spread_bps < 0
        or not 0 < participation <= 1
        or not 0 < stop_pct <= 1
        or type(fractional) is not bool
    ):
        raise ValueError("invalid execution assumptions")
    validate(df)
    engine = RiskEngine(float(capital), limits)
    dates = pd.DatetimeIndex(df.date.unique(), name="date")
    timetable = calendar().schedule.loc[dates]
    symbols = sorted(df.symbol.unique().tolist())
    n = len(symbols)
    signals = _targets(weights, dates, symbols)
    if limit_prices is not None:
        prices = _align(limit_prices, dates, symbols)
        if (prices <= 0).any() or np.isinf(prices).any():
            raise ValueError("invalid limit price")
    else:
        prices = np.full_like(signals, np.nan)

    bars = df.sort_values(["date", "symbol"])
    opens, closes, volumes, splits, dividends = (
        bars[name].to_numpy(dtype=float).reshape(-1, n)
        for name in ("open", "close", "volume", "split", "dividend")
    )
    pay_dates = {}
    if "dividend_pay_date" in bars:
        for k, raw in enumerate(bars.dividend_pay_date):
            if pd.notna(raw):
                pay = pd.Timestamp(raw)
                if pay.tz or pay != pay.normalize() or pay < dates[k // n]:
                    raise ValueError("invalid dividend payment date")
                pay_dates[divmod(k, n)] = pay

    book = _Book(float(capital), np.zeros(n), np.zeros(n))
    orders, daily = [], []
    weight_sum = np.zeros(n)
    cash_sum = 0.0
    schedule: dict[int, _Intent] = {}
    for i, day in enumerate(dates):
        date = day.strftime("%Y-%m-%d")
        opening = timetable.open.iat[i].to_pydatetime()
        closing = timetable.close.iat[i].to_pydatetime()
        prior_costs = book.costs
        notional = 0.0

        # Ex-date rights belong to shares held before today's open.
        if (splits[i] != 1).any():
            book.qty *= splits[i]
            for planned in schedule.values():
                planned.target *= splits[i]
                planned.limit /= splits[i]
        for j in np.flatnonzero(dividends[i]):
            due = pay_dates.get((i, j), pd.Timestamp.max)
            book.accrue(due, float(dividends[i, j] * book.qty[j]))
        book.release(day)
        equity_open, _ = book.mark(opens[i])
        engine.mark(opening, equity_open)
        worst = engine.drawdown

        # Targets were sized at the earlier close. Today's open can only reduce
        # the allowed quantity, never determine a new target.
        intent = schedule.pop(i, None)
        if intent is not None:
            changes = intent.target - book.qty
            for j in np.argsort(changes, kind="stable"):
                change = float(changes[j])
                if not isfinite(change):
                    continue
                requested = _shares(change, fractional)
                if requested == 0:
                    continue
                buy = change > 0
                sign = 1 if buy else -1
                reference = float(opens[i, j])
                price = reference * (1 + sign * cost_bps / 10_000)
                fee = fees.commission_per_share
                if not buy:
                    fee += fees.sale_fee_per_share + price * fees.sale_fee_bps / 10_000
                unit = price + sign * fee
                limit = float(intent.limit[j])
                order = dict(
                    date=date,
                    asof=intent.asof,
                    symbol=symbols[j],
                    side="buy" if buy else "sell",
                    requested=requested,
                    qty=0.0,
                    latency_sessions=1 if intent.emergency else latency,
                    spread_slippage=0.0,
                    commission=0.0,
                    regulatory_fee=0.0,
                    price=None,
                    limit=limit if isfinite(limit) else None,
                    cost=0.0,
                    pnl=None,
                    emergency=intent.emergency,
                    status="rejected",
                    reason="",
                )
                orders.append(order)
                if engine.halted and not intent.emergency:
                    order.update(status="cancelled", reason="halt")
                    continue
                # Limit-on-open approximation. No intrabar high/low fill assumptions.
                if isfinite(limit) and sign * (price - limit) >= 0:
                    order.update(status="unfilled", reason="limit")
                    continue
                # Prior-session volume only. Today's final volume is still unknown.
                capacity = _shares(
                    float(volumes[i - 1, j] * splits[i, j]) * participation, fractional
                )
                if capacity <= 0:
                    order.update(status="unfilled", reason="liquidity")
                    continue
                equity, exposure = book.mark(opens[i])
                allowed, reason = engine.check(
                    symbols[j],
                    sign * min(requested, capacity),
                    unit,
                    opening,
                    book.cash,
                    equity,
                    exposure,
                    float(book.qty[j]),
                    spread_bps=observed_spread_bps,
                    stop_pct=stop_pct,
                    client_id=date + "/" + symbols[j],
                )
                qty = abs(allowed) if fractional else _shares(allowed, False)
                if qty == 0:
                    order["reason"] = reason if not allowed else "lot_size"
                    continue
                cost = qty * (abs(price - reference) + fee)
                pnl = book.fill(day, j, sign * qty, unit, cost)
                notional += qty * reference
                engine.mark(opening, book.mark(opens[i])[0])
                worst = max(worst, engine.drawdown)
                order.update(
                    status="filled" if qty == requested else "partial",
                    reason="liquidity" if qty == capacity < requested else reason,
                    qty=qty,
                    price=price,
                    cost=cost,
                    spread_slippage=qty * abs(price - reference),
                    commission=qty * fees.commission_per_share,
                    regulatory_fee=qty * (fee - fees.commission_per_share),
                    pnl=pnl,
                )
        equity, exposure = book.mark(closes[i])
        state = engine.mark(closing, equity)
        if equity:
            weight_sum += (book.qty * closes[i]) / equity
            cash_sum += (book.cash + sum(book.receivables.values())) / equity
        if engine.halted:
            schedule.clear()
            if book.qty.any():
                schedule[i + 1] = _Intent(date, np.zeros(n), np.full(n, np.nan), True)
        elif np.isfinite(signals[i]).any():
            schedule[i + latency] = _Intent(date, equity * signals[i] / closes[i], prices[i].copy())

        pending = sum(
            float(np.nansum(np.maximum(s.target - book.qty, 0) * closes[i]))
            for s in schedule.values()
        )
        daily.append(
            dict(
                equity=equity,
                gross_equity=equity + book.costs,
                cash=book.cash,
                settled=book.cash,
                unsettled=sum(book.receivables.values()),
                exposure=exposure / equity if equity else 0,
                drawdown=engine.drawdown,
                worst_drawdown=max(worst, engine.drawdown),
                opening_equity=equity_open,
                cost=book.costs - prior_costs,
                turnover=notional / equity_open if equity_open else 0,
                pending=pending,
                realized=book.realized,
                unrealized=exposure - float(book.basis.sum()),
                state=state,
                **engine.losses,
            )
        )
    return ReplayResult(
        daily=pd.DataFrame(daily, index=dates),
        trades=[order for order in orders if order["qty"] > 0],
        positions={s: float(q) for s, q in zip(symbols, book.qty) if q > 0},
        orders=orders,
        average_weights={
            **{s: float(w) / len(dates) for s, w in zip(symbols, weight_sum) if w > 0},
            "Cash": cash_sum / len(dates),
        },
    )


def passive(df, symbol, capital, cost_bps=10, latency=1, weight=1.0):
    """Analytical fully invested comparator with explicit non-trading policy."""
    if symbol not in set(df.symbol):
        raise ValueError("unknown benchmark")
    if isinstance(weight, pd.Series):
        weights = weight.to_frame(symbol)
    else:
        weights = pd.DataFrame({symbol: [weight]}, index=pd.DatetimeIndex([df.date.iat[0]]))
    comparator = Limits(
        max_position=1,
        max_portfolio=1,
        max_order=1,
        risk_per_trade=1,
        daily_loss=1,
        weekly_loss=1,
        monthly_loss=1,
        reduce=0.999,
        pause=0.9999,
        emergency=1,
        max_spread_bps=10_000,
    )
    return replay(df, weights, capital, cost_bps, latency, limits=comparator)
