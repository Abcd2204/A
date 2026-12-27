from datetime import date

import pytest

from data.validation import calendar
from prop.cycles import Account
from prop.loss_controls import prepare_variants
from prop.micro_proxy import FailureExit, Idea, path
from prop.vwap_replay import adjusted_budget
from scripts.loss_attribution import attribution, comparisons
from scripts.loss_study import historical, paired
from scripts.loss_subsets import comparison


def bar(price):
    return price, price + 1, price - 1, price


def simulate(bars, *, level=100., delay=0, closes=2, end=110.):
    audit = {}
    result = path(Idea(100., tuple(bars), end, 10.), failure=FailureExit(level, closes, delay),
                  audit=audit)
    return result, audit


def test_failure_exit_is_lagged_and_irrevocable():
    seq = [(100, 101, 97, 98), bar(98), bar(102), bar(101), bar(600)]
    result, info = simulate(seq)
    assert info["reason"] == "failure" and info["exit_bar"] == 3
    assert info["confirmation_bar"] == 1 and result.net == -2
    seq[3:] = [(101, 9999, 2, 500), bar(3)]
    assert simulate(seq) == (result, info)
    seq[3:] = [bar(105), bar(103)]
    late, audit = simulate(seq, delay=1)
    assert audit["exit_bar"] == 4 and late.net == 2


def test_tie_resets_confirmation_and_time_exit_has_priority():
    seq = [bar(99), bar(100), bar(99), bar(100), bar(103)]
    assert simulate(seq)[1]["confirmation_bar"] is None
    result, info = simulate([bar(99), bar(98), bar(97)])
    assert info["reason"] == "time" and result.net == 16
    assert simulate([bar(99), bar(98), bar(97), bar(93)], closes=3)[1]["reason"] == "time"


@pytest.mark.parametrize("index,price,reason", [(1, 90., "stop"), (2, 88., "gap"), (3, 82., "gap")])
def test_stop_and_gap_preempt_failure(index, price, reason):
    seq = [bar(99), bar(98), bar(95), bar(105)]
    seq[index] = (98, 98, 89, 90) if index == 1 else bar(price)
    result, info = simulate(seq)
    assert info["reason"] == reason and info["exit_bar"] == index
    assert result.net == (price - 100)*2 - 4
    if index == 1:
        assert info["confirmation_bar"] is None


def test_trailing_stop_survives_early_exit_wait():
    seq = [bar(125)] * 13 + [bar(121), bar(121), bar(119), bar(118)]
    result, info = simulate(seq, level=122.)
    assert info["confirmation_bar"] == 14
    assert info["reason"] == "gap" and result.net == 34


def test_reduced_scale_cannot_increase_risk():
    acct = Account()
    day = date(2025, 1, 2)
    assert adjusted_budget(acct, day, .5) == 62.5
    acct.peak += 1000.
    assert adjusted_budget(acct, day, .5) == 31.25
    for value in (1.01, 0, True, float("nan")):
        with pytest.raises(ValueError):
            adjusted_budget(acct, day, value)
    with pytest.raises(ValueError):
        FailureExit(100., 0)


def test_portfolio_replay_and_frozen_attribution():
    dates = [d.date() for d in calendar().sessions_in_range("2025-01-02", "2025-02-28")]
    neutral = (100., 101., 99., 100., 10.)
    data = {day: [neutral] * 375 for day in dates[:30]}
    for day in dates[20:30]:
        data[day][28] = (100., 104., 99., 103., 25.)
        data[day][29] = (100., 102., 96., 98., 10.)
        data[day][33] = (99., 100., 98., 99., 10.)
        data[day][40] = (80., 81., 79., 80., 10.)
    book, info = prepare_variants(data)
    days = dates[20:30]
    tapes = {n: [book[d][n] for d in days] for n in (0, 1, 2, 3)}
    history, trades, trace = historical(days, tapes, set())
    assert history["unverified"]["trades"] == 0
    assert history["exit"]["contracts"] == 50 and history["exit"]["pnl"] == -300
    assert history["combined"]["pnl"] == -120
    records = list(comparisons(days, book, info, trades, trace))
    assert records[0]["entry_et"] == "10:01" and records[0]["guard_exit"] == "10:04"
    assert records[0]["confirmed"] == "10:02"
    summary = attribution(records)
    assert summary["fixed_exit"] == sum(t["qty"] * -6 for t in trades["baseline"])
    assert summary["original_losses"] == history["baseline"]["pnl"]
    checks = paired({"test": (days, tapes)}, width=10, draws=4)
    assert checks["paired"]["exit"]["both_better_count"] == 4


def test_equal_count_audit_uses_one_lot_and_both_periods():
    rows = [
        dict(day="2023-08-01", baseline_qty=2, baseline_net=30, half_qty=1, half_net=15),
        dict(day="2023-09-15", baseline_qty=1, baseline_net=-20, half_qty=0, half_net=0),
        dict(day="2025-02-03", baseline_qty=1, baseline_net=-5, half_qty=1, half_net=-5),
    ]
    summary = comparison(rows)
    assert summary["subsets"] == 2 and summary["at_least_half"] == 1
    assert summary["median"] == -7.5 and summary["half_without_top_win"] == -5
    rows[0]["half_net"] = 12
    with pytest.raises(ValueError):
        comparison(rows)
