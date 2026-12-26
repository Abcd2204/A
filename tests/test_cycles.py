"""Offline unit and integration tests for the isolated research replay."""
from datetime import date, timedelta

import pytest

from data.validation import sessions
from prop.cycles import Account, IDLE, Outcome, Scenario
from prop.micro_proxy import Idea, allowed, path, setup, order_cap
from scripts.cycle_study import ceiling, evaluate, panel, rolls

DAY = date(2023, 1, 3)


def day(i):
    return DAY + timedelta(days=i)


def test_no_reset_or_double_count():
    acct = Account()
    acct.settle(day(0), Outcome(6000, 6000, 0, 0))
    assert acct.budget(day(1)) == 0 and acct.wins == 0
    for i in range(1, 10):
        acct.settle(day(i), IDLE)
    assert acct.completed == [6000] and acct.budget(day(10)) == 125
    acct.settle(day(10), Outcome(-2000, 0, -2000, 2000))
    assert acct.breached and acct.wins == 1 and acct.budget(day(11)) == 0
    with pytest.raises(ValueError):
        acct.settle(day(11), IDLE)


@pytest.mark.parametrize("n", [7, 8, 9, 10, 11])
def test_count_completed_windows(n):
    acct = Account()
    for i in range(125):
        acct.settle(day(i), Outcome(300, 300, 0, 0) if i < n*10 or i>=120 else IDLE)
    report = acct.report()
    assert report["completed"] == 12 and report["wins"] == n
    assert report["eight"] is (n>=8) and report["ten"] is (n>=10)


def test_unrealized_drawdown_overrules_profit():
    acct = Account()
    for i in range(9):
        acct.settle(day(i), IDLE)
    acct.settle(day(9), Outcome(3000, 4000, 0, 2000))
    assert acct.breached and not acct.completed


def test_chronology_and_risk():
    acct = Account()
    acct.settle(day(0), Outcome(-1000, 0, -1000, 1000))
    assert acct.budget(day(1)) == 0
    assert acct.budget(day(7)) == pytest.approx(61.25)
    with pytest.raises(ValueError):
        acct.settle(day(0), IDLE)
    with pytest.raises(ValueError):
        Outcome(100, 500, -10, 50)
    with pytest.raises(ValueError):
        Scenario(target=0)


def test_signal_lag():
    bars = [(100, 101, 99, 100)]*14 + [(100, 103, 100, 102)]*15
    bars += [(90, 200, 80, 150), (104, 110, 98, 100), (106, 108, 101, 106)]
    idea = setup(bars, "opening")
    assert idea.width == 10 and idea.entry == 104 and idea.exit == 106
    assert setup(bars, "filtered") is None
    assert setup(bars, "cash") is None
    bars[28] = (100, 103, 98, 101)
    assert setup(bars, "opening") is None
    assert setup(bars, "pullback") is not None


def test_gaps_stops_and_costs():
    idea = Idea(100, ((100, 120, 89, 110),), 180, 10)
    assert path(idea) == Outcome(-24, 36, -24, 60)
    gap = Idea(100, ((100, 101, 95, 98), (75, 130, 65, 110)), 101, 10)
    assert path(gap).net == -54 and path(gap, 2).net == -58
    assert allowed(idea, 50000, 24, 1)
    assert not allowed(idea, 50000, 24, 2)
    assert not allowed(idea, 200, 125, 1)
    assert not allowed(idea, 50000, 0, 1)


def test_trail_active_next_minute():
    bars = ((100, 125, 95, 122),)*15 + ((120, 125, 93, 124),)
    assert path(Idea(100, bars, 125, 10)).net == -14


def test_continuous_replay_and_ex_post_bound():
    idea = Idea(100, ((100, 150, 100, 144),), 140, 10)
    dates = [day(i) for i in range(11)]
    report = evaluate({d:(idea,path(idea)) for d in dates}, dates, Scenario(target=76), 1)
    assert report["wins"] == 1 and report["trades"] == 2
    bound = ceiling({d:idea.bars for d in dates}, [("x", dates)], Scenario())
    assert bound["x"] == dict(windows=1, possible=0, largest=1000,
                               timed_possible=0, timed_maximum=1000)
    with pytest.raises(ValueError, match="Source revised"):
        panel(b"wrong")


def test_exclude_whole_cohorts_with_missing_minutes():
    dates = [x.date() for x in sessions("2023-01-01", "2025-11-30") if x.year != 2024]
    assert [label for label, days in rolls(dates)] == [
        "2023-05", "2023-06", "2023-07", "2025-01", "2025-02"
    ]


def test_no_limit_touch_fill_or_reentry_after_freeze():
    cap = order_cap(50000)
    assert not allowed(Idea(cap - .50, (), cap, 10), 50000, 125, 1)
    assert allowed(Idea(cap - .75, (), cap, 10), 50000, 125, 1)
    acct = Account()
    acct.settle(day(0), Outcome(-1800, 0, -1800, 1800))
    assert acct.report()["frozen"] and not acct.breached
    assert acct.budget(day(45)) == 0


def test_delay_fade_and_recovery_use_only_prior_bars():
    bars = [(100, 102, 97, 99)] * 14 + [(99, 100, 90, 91)] * 15
    bars += [(92, 94, 90, 93)] * 31 + [(93, 106, 92, 104)] * 29
    bars += [(110, 112, 102, 105), (105, 116, 104, 115), (115, 119, 113, 116)] * 2
    assert setup(bars, "fade").entry == 92
    assert setup(bars, "timed").entry == 92
    assert setup(bars, "recovery").entry == 105
    assert setup(bars, "recovery", 1).entry == 115
    bars[89] = (100, 101, 80, 84)
    assert setup(bars, "recovery").entry == 105
    bars[88] = (96, 98, 91, 92)
    assert setup(bars, "recovery") is None
    with pytest.raises(ValueError):
        setup(bars, "fade", -1)


def test_hindsight_bound_respects_times():
    dates = [day(i) for i in range(10)]
    bars = [(100, 300, 90, 110)] * 30 + [(100, 110, 90, 100)] * 70
    result = ceiling({d:bars for d in dates}, [("x", dates)], Scenario())["x"]
    assert result["possible"] == 1 and result["timed_possible"] == 0
    assert result["timed_maximum"] == 200
