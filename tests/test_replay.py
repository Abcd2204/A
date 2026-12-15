"""Accounting regressions. All input values are constructed fixtures."""

import json

import numpy as np
import pandas as pd
import pytest

from backtesting import ExecutionCosts, passive, replay
from data import sessions, synthetic
from risk import Limits


def prices(values, start="2024-05-20", volume=1_000_000):
    days = sessions(start, "2024-10-31")[: len(values)]
    return pd.DataFrame(
        dict(
            date=days,
            symbol="SPY",
            open=values,
            high=values,
            low=values,
            close=values,
            volume=volume,
            dividend=0.0,
            split=1.0,
        )
    )


def signal(df, values):
    return pd.DataFrame({"SPY": values}, index=df.date[: len(values)])


def test_execution_is_after_signal_and_quantity_frozen():
    bars = prices([100, 50, 200])
    r = replay(bars, signal(bars, [0.1]), 1000, 0)
    assert r.trades[0]["date"] == "2024-05-21"
    assert r.trades[0]["asof"] == "2024-05-20"
    assert r.trades[0]["qty"] == 1
    assert list(r.daily.equity) == [1000, 1000, 1150]
    assert list(r.daily.pending) == [100, 0, 0]
    lagged = replay(bars, signal(bars, [0.1]), 1000, 0, 2)
    assert lagged.trades[0]["date"] == "2024-05-22"
    assert lagged.trades[0]["qty"] == 0.625  # risk can reduce at gap
    with pytest.raises(ValueError):
        replay(bars, signal(bars, [0.1]), 1000, 0, 0)


def test_no_future_or_intrabar_liquidity_leakage():
    bars = prices([50, 50, 50])
    orders = signal(bars, [0.1])
    result = replay(bars, orders, 1000)
    bars.loc[1, ["volume", "high", "low", "close"]] = [1, 500, 1, 3]
    bars.loc[2, ["open", "high", "low", "close"]] = 3
    assert replay(bars, orders, 1000).trades[0] == result.trades[0]


def test_spread_fees_and_avg_basis():
    bars = prices([100, 100, 110, 110])
    fees = ExecutionCosts(commission_per_share=0.01, sale_fee_per_share=0.02, sale_fee_bps=1)
    r = replay(bars, signal(bars, [0.1, 0]), 1000, 10, fees=fees)
    assert r.daily.turnover.iat[1] == 0.1
    assert r.trades[0]["price"] == pytest.approx(100.1)
    assert r.trades[1]["price"] == pytest.approx(109.89)
    total_cost = 0.11 + 0.11 + 0.03 + 0.010989
    assert r.daily.cost.sum() == pytest.approx(total_cost)
    assert r.trades[1]["pnl"] == pytest.approx(10 - total_cost)
    assert r.daily.equity.iat[-1] == pytest.approx(1010 - total_cost)
    assert r.daily.gross_equity.iat[-1] == pytest.approx(1010)
    assert r.positions == {}
    json.dumps(r.orders, allow_nan=False)


@pytest.mark.parametrize(
    ("start", "expected"),
    [
        ("2024-05-22", "2024-05-29"),  # Friday sale T+2 around Memorial day
        ("2024-05-23", "2024-05-29"),  # Tuesday sale T+1
        ("2024-10-09", "2024-10-15"),  # bank holiday but NYSE open Monday
        ("2017-08-28", "2017-09-05"),  # T+3 around Labor Day
    ],
)
def test_settlement(start, expected):
    bars = prices([100] * 7, start)
    r = replay(bars, signal(bars, [0.1, 0]), 1000, 0)
    assert r.daily.unsettled.iat[2] == 100
    assert r.daily.cash.iat[2] == 900
    assert r.daily.cash.iloc[2:].loc[lambda s: s == 1000].index.min() == pd.Timestamp(expected)


def test_settled_funds_only_no_same_open_reinvestment():
    bars = prices([100] * 5)
    r = replay(
        bars,
        signal(bars, [1, 0, 1, 1]),
        1000,
        0,
        limits=Limits(max_position=1, max_portfolio=1, max_order=1, risk_per_trade=1),
    )
    assert r.orders[2]["status"] == "rejected"
    assert r.daily.cash.iat[3] == 0 and r.daily.unsettled.iat[3] == 1000
    assert r.orders[3]["qty"] == 10
    assert r.daily.cash.min() >= 0


def test_corporate_actions_post_split_ex_date_pay_date():
    bars = prices([100, 100, 49, 49, 49])
    bars.loc[2, ["split", "dividend"]] = [2, 1]
    bars["dividend_pay_date"] = pd.NaT
    bars.loc[2, "dividend_pay_date"] = bars.date.iat[4]
    r = replay(bars, signal(bars, [0.1, 0.1]), 1000, 0)
    assert r.positions == {"SPY": 2}
    assert len(r.orders) == 1  # queued target also split adjusted
    assert r.daily.unsettled.iat[2] == 2
    assert r.daily.cash.iat[4] == 902
    assert r.daily.realized.iat[-1] == 2
    assert r.daily.unrealized.iat[-1] == -2
    assert (r.daily.equity == 1000).all()
    # No entitlement for a purchase on the ex date.
    bought = replay(bars, signal(bars, [0, 0.1]), 1000, 0)
    assert bought.daily.realized.sum() == 0


def test_dividend_without_pay_date_not_spendable_and_bad_date_rejected():
    bars = prices([100, 100, 99, 99])
    bars.loc[2, "dividend"] = 1
    r = replay(bars, signal(bars, [0.1]), 1000, 0)
    assert r.daily.cash.iat[-1] == 900 and r.daily.unsettled.iat[-1] == 1
    bars["dividend_pay_date"] = pd.NaT
    bars.loc[2, "dividend_pay_date"] = bars.date.iat[1]
    with pytest.raises(ValueError):
        replay(bars, signal(bars, [0.1]), 1000, 0)


def test_limit_not_filled_at_touch_or_from_intrabar_low():
    bars = prices([100] * 3)
    bars.loc[1, "low"] = 75
    orders = signal(bars, [0.1, 0.1])
    r = replay(bars, orders, 1000, 0, limit_prices=signal(bars, [100, 101]))
    assert r.orders[0]["status"] == "unfilled"
    assert r.trades[0]["date"] == "2024-05-22"


def test_partial_liquidity_and_unfilled_odd_lot():
    bars = prices([10] * 4, volume=2000)
    bars.loc[1, "volume"] = 1
    r = replay(bars, signal(bars, [0.1, 0.1]), 1000, 0, fractional=False)
    assert r.orders[0]["status"] == "partial" and r.trades[0]["qty"] == 2
    assert r.orders[0]["reason"] == "liquidity"
    assert r.orders[1]["status"] == "unfilled"
    assert r.positions == {"SPY": 2}


def test_emergency_gap_cancels_entries_and_retries_exit_without_false_flat():
    bars = prices([10, 10, 1, 1, 1])
    bars.loc[2, "volume"] = 2000
    r = replay(bars, signal(bars, [0.125, 0.2, 0.125, 0.125]), 1000, 0)
    assert r.daily.state.iat[2] == "emergency"
    assert r.daily.drawdown.iat[2] > 0.1
    assert r.orders[1]["status"] == "cancelled"
    assert r.orders[2]["emergency"] and r.orders[2]["status"] == "partial"
    assert r.daily.exposure.iat[3] > 0
    assert r.orders[3]["status"] == "filled" and r.positions == {}


def test_sleeves_net_before_checks_and_cash_benchmark():
    bars = prices([10] * 3)
    r = replay(bars, {"first": signal(bars, [0.2]), "second": signal(bars, [0])}, 1000, 0)
    assert r.positions == {"SPY": 10}
    assert passive(bars, "SPY", 1000, 0).positions == {"SPY": 100}
    assert passive(bars, "SPY", 1000, 0, weight=signal(bars, [0.2, 0]).SPY).positions == {}
    assert replay(bars, signal(bars, [0]), 1000, 0).positions == {}


@pytest.mark.parametrize("bad", [-0.1, 1.1, np.inf])
def test_non_cash_weights_rejected(bad):
    bars = prices([100] * 2)
    with pytest.raises(ValueError):
        replay(bars, signal(bars, [bad]), 1000)


def test_portfolio_identity_under_turnover():
    df = synthetic(["SPY", "QQQ", "DIA"], "2023-01-01", "2024-01-10")
    weights = df.pivot(index="date", columns="symbol", values="close")
    weights.iloc[::2, :] = 0.2
    weights.iloc[1::2, :] = 0.05
    r = replay(df, weights, 1000)
    d = r.daily
    assert d.cash.min() >= 0 and d.unsettled.min() >= 0
    assert (d.exposure.between(0, 1)).all()
    assert np.allclose(d.equity, 1000 + d.realized + d.unrealized)
    assert np.allclose(d.equity, d.cash + d.unsettled + d.exposure * d.equity)
    assert np.allclose(d.gross_equity, d.equity + d.cost.cumsum())
    assert d.cost.sum() > 0


def test_opening_gap_drawdown_visible_after_recovery():
    bars = prices([10, 10, 10])
    bars.loc[2, ["open", "low"]] = 1
    r = replay(bars, signal(bars, [0.125]), 1000, 0)
    assert r.daily.drawdown.iat[-1] == 0
    assert r.daily.worst_drawdown.iat[-1] == pytest.approx(0.1125)
    assert r.daily.state.iat[-1] == "emergency"
    assert r.positions == {"SPY": 12.5}  # no future session for an exit


def test_cost_stress_is_distinct_from_spread_guard():
    bars = prices([10, 10])
    weights = signal(bars, [0.1])
    stress = replay(bars, weights, 1000, 60)
    assert stress.trades[0]["cost"] == pytest.approx(0.6)
    assert stress.trades[0]["spread_slippage"] == pytest.approx(0.6)
    assert stress.daily.worst_drawdown.iat[1] == pytest.approx(0.0006)
    blocked = replay(bars, weights, 1000, 10, observed_spread_bps=31)
    assert blocked.orders[0]["reason"] == "spread"
    assert not blocked.positions


def test_fractional_exit_no_rounding_dust():
    bars = prices([10, 10, 10])
    r = replay(bars, signal(bars, [0.01014005, 0]), 1000, 0)
    assert r.trades[0]["qty"] == 1.014005
    assert not r.positions


def test_reject_signals_outside_replay_and_duplicate_dates():
    bars = prices([10, 10, 10])
    weights = signal(bars, [0.1])
    with pytest.raises(ValueError):
        replay(bars, pd.concat([weights, weights]), 1000)
    with pytest.raises(ValueError):
        replay(bars.iloc[1:], weights, 1000)


def test_average_weights_include_receivables_and_closed_positions():
    bars = prices([100] * 4)
    r = replay(bars, signal(bars, [0.1, 0]), 1000, 0)
    assert r.positions == {}
    assert r.average_weights == pytest.approx({"Cash": 0.975, "SPY": 0.025})
    assert replay(bars, signal(bars, [0]), 1000, 0).average_weights == {"Cash": 1}
