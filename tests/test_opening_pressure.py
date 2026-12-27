from datetime import date, timedelta

import pytest

from prop.mnq_risk import size
from prop.opening_pressure import (
    capacity_bucket, ceiling_windows, daily_ceiling, gate, late_session, prepare_late,
)
from prop.vwap_replay import replay
from scripts.audit_pressure import net_envelope
from scripts.opening_pressure_study import (
    BASE, historical, paired_histories, sign_diagnostics,
)


def fixture_bars():
    bars = [(100, 101, 99, 100)] * 375
    bars[28] = (100, 102, 99, 101)
    bars[300] = (100, 120, 80, 100)
    bars[-1] = (110, 110, 110, 110)
    return bars


def test_clock_signal_and_risk_are_causal():
    bars = fixture_bars()
    before = late_session(bars)
    assert before.sign == 1 and before.timed.trigger.width == 20
    assert capacity_bucket(before) == 2
    bars[329] = (99, 1000, 1, 600)
    bars[330] = (102, 103, 101, 102)
    bars[331] = (103, 104, 102, 103)
    after = late_session(bars)
    assert before.timed.trigger == after.timed.trigger
    assert before.sign == after.sign and capacity_bucket(after) == 2
    assert after.timed.fills[1, 0][0] == 102
    assert after.timed.fills[1, 1][0] == 103
    assert gate(after, -1).timed is None
    assert gate(after, 1) == gate(after, 0)
    bars[28] = (100, 101, 99, 100)
    tie = late_session(bars)
    assert tie.sign == 0 and gate(tie, 0).timed
    for side in (-1, 1):
        assert gate(tie, side).timed is None


def test_post_exit_high_and_gap_are_never_profits():
    bars = fixture_bars()
    before = daily_ceiling(bars)
    assert before["positive_only"] == 32
    assert before["close_gross"] == 40
    bars[-1] = (110, 5000, 1, 4500)
    assert daily_ceiling(bars) == before
    bars[331] = (50, 95, 48, 93)
    assert late_session(bars).timed.fills[1, 0][1].net == -104
    assert daily_ceiling(bars)["close_only"] == 0


def test_short_session_counts_and_held_year_rejected():
    bars = fixture_bars()
    short = late_session(bars[:195])
    assert short.timed is None and daily_ceiling(bars[:195])["close_only"] == 0
    with pytest.raises(ValueError):
        late_session(bars[:-1])
    with pytest.raises(ValueError):
        prepare_late({date(2024, 2, 1): bars})
    days = [date(2025, 1, 2) + timedelta(days=i) for i in range(10)]
    row, audit = replay(days, [short] + [late_session(bars)] * 9, BASE)
    assert row["completed"] == 1 and len(audit) == 9 and row["pnl"] == 288


def test_upper_bound_prefers_cash_and_uses_one_slot_per_day():
    bars = fixture_bars()
    bars[300] = (100, 101, 99, 100)
    limit = daily_ceiling(bars)
    assert limit["base"] == 5 * 16 and limit["single"] == 16
    assert limit["double"] == size(10, 125, 2, mode="adaptive") * 12
    blocks = ceiling_windows([{"a": 300}] * 10 + [{"a": 5000}] * 9)
    assert blocks["a"] == {"possible": 1, "net_or_gross": [3000]}
    bars[-1] = (99, 99, 99, 99)
    assert daily_ceiling(bars)["base"] == 0


def test_paired_draws_and_control_accounting():
    days = [date(2025, 2, d) for d in (3, 4, 5, 6, 7, 10, 11, 12, 13, 14)]
    up, down = fixture_bars(), fixture_bars()
    down[28] = (100, 101, 98, 99)
    raw = [late_session(up), late_session(down)] * 5
    sides = {s: [gate(item, s) for item in raw] for s in (-1, 0, 1)}
    rows, ledger = historical(days, sides, {days[0]})
    assert rows["positive"]["trades"] == rows["negative"]["trades"] == len(ledger) == 5
    assert rows["unverified"]["trades"] == 0 and rows["skip_events"]["trades"] == 4
    assert rows["positive"]["pnl"] == 160
    assert rows["positive"]["attribution"]["without_top_win"] == 128
    control = sign_diagnostics(days, raw, draws=5)
    assert control["pnl_trades_contracts"][1] == [160, 5, 10]
    result = paired_histories({"test": (days, sides)}, 10, draws=5)
    assert result["pooled_delta"]["cash"] == [160] * 5
    assert result["pooled_delta"]["timed"] == [-160] * 5
    assert result["pooled_delta"]["negative"] == [0] * 5


def test_independent_envelope_trailing_stop_and_intraday_gap():
    bars = fixture_bars()
    bars[330:346] = [(100, 145, 98, 141)] * 16
    bars[346] = (80, 135, 80, 115)
    for sample in (bars, bars[:195]):
        main = daily_ceiling(sample)
        independent = net_envelope(sample)
        assert all(main[k] == value for k, value in independent.items())
