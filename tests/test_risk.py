from datetime import UTC, datetime, timedelta
from math import nan

import pytest

from risk import Limits, RiskEngine

NOW = datetime(2025, 1, 3, 15, tzinfo=UTC)


def order(engine, **kwargs):
    values = dict(
        symbol="SPY",
        shares=100,
        price=100,
        at=NOW,
        cash=10000,
        equity=10000,
        exposure=0,
        position=0,
    )
    return engine.check(**(values | kwargs))


def test_size_uses_planned_loss_position_exposure_pending_and_settled_cash():
    e = RiskEngine(10000)
    assert order(e)[0] == 12.5
    assert order(e, cash=120)[0] == 1.2
    assert order(e, position=23)[0] == 2
    assert order(e, exposure=9200, pending=100)[0] == 2
    assert order(e, shares=-10, position=2)[0] == -2
    assert order(e, cash=-1)[0] == 0


@pytest.mark.parametrize(
    "kwargs,reason",
    [
        ({"age_seconds": 31}, "stale"),
        ({"spread_bps": 31}, "spread"),
        ({"stop_pct": 0}, "invalid"),
        ({"price": nan}, "invalid"),
        ({"cash": nan}, "invalid"),
    ],
)
def test_guardrails(kwargs, reason):
    assert order(RiskEngine(10000), **kwargs) == (0, reason)


def test_overnight_frequency_duplicates():
    e = RiskEngine(10000, Limits(max_per_minute=1, allow_overnight=False))
    assert order(e) == (0, "overnight")
    assert order(e, overnight=False, client_id="x")[0] > 0
    assert order(e, client_id="x") == (0, "duplicate")
    assert order(e) == (0, "frequency")


def test_calendar_rollover_and_emergency_latch():
    e = RiskEngine(10000)
    assert e.mark(NOW, 9950) == "pause"
    assert e.mark(NOW + timedelta(days=3), 9950) == "normal"
    assert e.losses == dict(daily_loss=0, weekly_loss=0, monthly_loss=0.005)
    assert e.mark(NOW + timedelta(days=4), 9000) == "emergency"
    t = NOW + timedelta(days=40)
    assert order(e, at=t) == (0, "emergency")
    assert order(e, at=t, shares=-1, position=1)[0] == -1


def test_absolute_reduction_and_pause_after_period_reset():
    e = RiskEngine(10000)
    e.mark(NOW, 9500)
    t = NOW + timedelta(days=40)
    assert e.mark(t, 9500) == "reduce"
    assert order(e, at=t, equity=9500)[0] == 5.9375
    e.mark(t, 9300)
    assert e.mark(t + timedelta(days=40), 9300) == "pause"


def test_invalid_input_fails_closed():
    with pytest.raises(ValueError):
        Limits(max_portfolio=2)
    e = RiskEngine(10000)
    with pytest.raises(ValueError):
        e.mark(NOW.replace(tzinfo=None), 10000)
    assert e.halted


def test_decimal_sizing_regression():
    assert order(RiskEngine(10000), shares=1.014005)[0] == 1.014005


def test_independent_loss_windows():
    # Override other stops to isolate one rolling calendar budget.
    weekly = RiskEngine(10000, Limits(daily_loss=0.99))
    assert weekly.mark(NOW, 9850) == "pause"
    assert weekly.mark(NOW + timedelta(days=3), 9850) == "normal"
    monthly = RiskEngine(10000, Limits(daily_loss=0.99, weekly_loss=0.99))
    assert monthly.mark(NOW, 9700) == "pause"
    assert monthly.mark(NOW + timedelta(days=3), 9700) == "pause"
