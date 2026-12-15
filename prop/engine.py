"""Offline account-level simulation. No broker or platform dependency."""

from dataclasses import dataclass

import numpy as np
import pandas as pd

from .rules import Rules

EPS = 1e-8
MONTH = 21


@dataclass(frozen=True)
class Session:
    net_return: float
    marks: tuple[float, ...]
    orders: int
    active: bool
    overnight: bool
    weekend: bool
    news_trade: bool


def prepare(returns: pd.Series, events: pd.DataFrame | None, rules: Rules):
    idx = returns.index
    if (
        not isinstance(idx, pd.DatetimeIndex)
        or idx.tz is not None
        or idx.hasnans
        or not idx.is_monotonic_increasing
        or not idx.is_unique
        or not idx.equals(idx.normalize())
        or len(returns) == 0
    ):
        raise ValueError("Expected unique sorted naive session dates")
    if not pd.api.types.is_numeric_dtype(returns.dtype) or pd.api.types.is_bool_dtype(returns):
        raise ValueError("Numeric net returns required")
    arr = returns.to_numpy(dtype=float)
    if not np.isfinite(arr).all() or np.any(arr < -1) or np.any(arr > 100):
        raise ValueError("Invalid daily net returns")
    if events is None:
        events = pd.DataFrame(index=idx)
    if not events.index.equals(idx) or not events.columns.is_unique:
        raise ValueError("Events must align exactly with returns")
    required = {
        "orders": rules.max_orders_per_session is not None,
        "traded": False,
        "news_trade": not rules.allow_news,
        "overnight": rules.require_flat or not rules.allow_overnight,
        "weekend": not rules.allow_weekend and rules.allow_overnight,
        "marks": "intraday" in (rules.drawdown_check, rules.daily_check),
    }
    for name, needed in required.items():
        if needed and name not in events:
            raise ValueError(f"Missing required event data: {name}")
    for name in ("overnight", "weekend", "news_trade", "traded"):
        if name in events and (
            not pd.api.types.is_bool_dtype(events[name]) or events[name].isna().any()
        ):
            raise ValueError(f"{name} requires Boolean values")
    if "orders" in events and (
        not pd.api.types.is_integer_dtype(events.orders)
        or events.orders.isna().any()
        or (events.orders < 0).any()
    ):
        raise ValueError("Order counts must be nonnegative integers")
    sessions = []
    for r, ev in zip(arr.tolist(), events.reindex(columns=list(required)).to_dict("records")):

        def flag(key):
            return key in events and bool(ev[key])

        if flag("weekend") and "overnight" in events and not flag("overnight"):
            raise ValueError("Weekend holdings must be overnight holdings")
        marks = ()
        if required["marks"]:
            values = np.asarray(ev["marks"], dtype=float)
            if (
                values.ndim != 1
                or not 1 <= len(values) <= 1440
                or not np.isfinite(values).all()
                or np.any(values < -1)
                or np.any(values > 100)
            ):
                raise ValueError("Need ordered intraday returns from prior close")
            marks = tuple(values.tolist())
        orders = int(ev["orders"]) if "orders" in events else int(r != 0)
        sessions.append(
            Session(
                r,
                marks,
                orders,
                flag("traded") if "traded" in events else orders > 0,
                flag("overnight"),
                flag("weekend"),
                flag("news_trade"),
            )
        )
    return sessions


@dataclass
class Outcome:
    pass_session: int | None
    termination: str | None
    breaches: list[str]
    payouts: np.ndarray
    fees: np.ndarray
    evaluation_cost: float
    withdrawals: int
    resets: int
    stop_session: int | None


def _minimum(rules, peak):
    floor = rules.nominal_usd - rules.static_drawdown_usd
    if rules.trailing_drawdown_usd is not None:
        floor = max(floor, peak - rules.trailing_drawdown_usd)
    return floor


def _check(day, rules, balance, peak):
    if not rules.allow_news and day.news_trade:
        return balance, peak, "news"
    if not rules.allow_overnight and day.overnight:
        return balance, peak, "overnight"
    if not rules.allow_weekend and day.weekend:
        return balance, peak, "weekend"
    if rules.max_orders_per_session is not None and day.orders > rules.max_orders_per_session:
        return balance, peak, "frequency"

    # Cap at nominal even after a winning streak. Never borrow after a loss.
    notional = min(balance, rules.nominal_usd)
    for value in day.marks:
        equity = balance + notional * value
        if rules.daily_check == "intraday" and equity <= balance - rules.daily_loss_usd + EPS:
            return equity, peak, "daily_loss"
        if rules.drawdown_check == "intraday":
            peak = max(peak, equity)
            if equity <= _minimum(rules, peak) + EPS:
                return equity, peak, "drawdown"
    close = balance + notional * day.net_return
    peak = max(peak, close)
    if close <= balance - rules.daily_loss_usd + EPS:
        return close, peak, "daily_loss"
    if close <= _minimum(rules, peak) + EPS:
        return close, peak, "drawdown"
    return close, peak, None


def simulate(sessions: list[Session], rules: Rules) -> Outcome:
    """Replay one path, retaining external cash flows separately from simulated equity."""
    out = Outcome(
        None,
        None,
        [],
        np.zeros(len(sessions)),
        np.zeros(len(sessions)),
        rules.evaluation_fee_usd,
        0,
        0,
        None,
    )
    out.fees[0] = rules.evaluation_fee_usd
    balance = peak = rules.nominal_usd
    elapsed = active = 0
    best_day = cycle_profit = 0.0
    for i, day in enumerate(sessions):
        evaluating = out.pass_session is None
        if i % MONTH == 0:
            out.fees[i] += rules.subscription_usd
            if evaluating:
                out.evaluation_cost += rules.subscription_usd
        elapsed += 1
        active += int(day.active)
        before = balance
        balance, peak, reason = _check(day, rules, before, peak)
        pnl = balance - before
        cycle_profit += pnl
        best_day = max(best_day, pnl)
        consistent = cycle_profit > EPS and (
            best_day <= rules.max_best_day_fraction * cycle_profit + EPS
        )
        eligible = consistent and not (rules.require_flat and day.overnight)
        if not reason and evaluating:
            if (
                eligible
                and active >= rules.minimum_trading_days
                and cycle_profit + EPS >= rules.target_usd
            ):
                out.pass_session = i + 1
                # Evaluation gains are never withdrawable. New account starts next session.
                balance = peak = rules.nominal_usd
                elapsed = active = 0
                best_day = cycle_profit = 0.0
                continue
            if rules.maximum_evaluation_sessions and elapsed >= rules.maximum_evaluation_sessions:
                reason = "deadline"
        if reason:
            out.breaches.append(reason)
            if evaluating and out.resets < rules.max_resets and i + 1 < len(sessions):
                out.resets += 1
                out.fees[i + 1] += rules.reset_fee_usd
                out.evaluation_cost += rules.reset_fee_usd
                balance = peak = rules.nominal_usd
                elapsed = active = 0
                best_day = cycle_profit = 0.0
                continue
            out.termination = reason
            out.stop_session = i + 1
            break
        if (
            not evaluating
            and eligible
            and elapsed >= rules.payout_wait_sessions
            and active >= rules.payout_min_trading_days
        ):
            # Never withdraw through the loss floor. Reserve configurable loss capacity.
            gross = min(
                balance - rules.nominal_usd - rules.retained_profit_usd,
                balance - _minimum(rules, peak) - rules.minimum_post_withdrawal_headroom_usd,
                rules.max_withdrawal_usd,
            )
            reward = gross * rules.trader_share
            if gross + EPS >= rules.min_withdrawal_usd and reward > rules.withdrawal_fee_usd:
                balance -= gross
                out.payouts[i] = reward
                out.fees[i] += rules.withdrawal_fee_usd
                out.withdrawals += 1
                elapsed = active = 0
                best_day = cycle_profit = 0.0
    return out
