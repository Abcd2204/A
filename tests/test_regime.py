"""Offline causal and account tests. Synthetic prices have no evidential value."""
from dataclasses import replace
from datetime import date

import numpy as np
import pytest

from data.validation import sessions
from prop.cycles import Account, IDLE, Outcome
from prop.micro_proxy import Idea
from prop.regime_engine import (
    POLICIES, Opportunity, Session, choose, fit_dates, prepare_day, reason,
    replay, training_day, walk_forward,
)
from prop.regime_models import (
    fit_models, garch_sigma, signal, slots, transitions,
)
from prop.regime_risk import Reserve, block_indices, headroom
from scripts.regime_study import paired_ranges, stress_stats


def history_days():
    return [x.date() for x in sessions("2023-01-03", "2023-05-02")]


def bars(delta=0):
    data = [(100, 101, 99, 100)] * 375
    for i in (30, 90, 150, 210, 270, 330):
        data[i-2] = (100, 107, 100, 105 + delta)
        data[i] = (101, 105, 99, 102)
    data[-1] = (110, 113, 107, 111)
    return data


DAY = date(2023, 4, 3)
SAFE = Reserve((np.array([1900., 2000.]),))


def test_clock_and_early_close():
    data = bars()
    assert slots(data) == [30, 90, 150, 210, 270, 330]
    assert slots(data[:195]) == [30, 90, 150]
    assert signal(data[:29], 30).family == "trend"
    with pytest.raises(ValueError):
        signal(data[:30], 30)
    data[13] = (100, 100, 96, 97)
    data[28] = (99, 102, 98, 100)
    assert signal(data[:29], 30).family == "reversal"


def test_transition_uses_executable_horizon_and_smoothing():
    data = bars()[:75]
    data[59] = (100, 100, 90, 90)
    m = transitions([data])
    np.testing.assert_allclose(m.sum(axis=1), 1)
    np.testing.assert_allclose(m[2], [.5, .25, .25])
    data[60] = (100, 300, 99, 300)
    np.testing.assert_array_equal(transitions([data]), m)


def test_variance_forecasts_react_to_known_shocks():
    quiet = [(100, 100, 100, 100)] * 29
    assert garch_sigma(quiet, 4) < garch_sigma(quiet[:-1] + [(100, 102, 99, 102)], 4)
    with pytest.raises(ValueError):
        garch_sigma(quiet, float("nan"))


def test_blocks_do_not_cross_gaps():
    dates = history_days()
    short = dates[:16] + dates[22:40]
    blocks = block_indices(short, 20, 5, 200, 1)
    positions = np.array([dates.index(d) for d in short])
    assert (np.diff(positions[blocks].reshape(-1, 5), axis=1) == 1).all()
    with pytest.raises(ValueError):
        block_indices(short[:3], 20, 5, 1, 1)


def test_projected_breach_counts_intraday_ordering_and_equality():
    outcomes = [Outcome(300, 400, -100, 100), Outcome(-100, 0, -100, 100)]
    limits = headroom(outcomes, np.array([[0, 1], [1, 1]]), 2000)
    np.testing.assert_array_equal(limits, [1800, 1900])
    stress = Reserve((limits,))
    assert stress.failure_rate(1675, 125, 2000) == .5
    assert stress.failure_rate(1674, 125, 2000) == 0
    breach = Outcome(3000, 4000, 0, 2000)
    assert headroom([breach], np.array([[0]]), 2000)[0] == 0


def option(pnl=10, entry=100):
    pair = (Idea(entry, (), 110, 10), Outcome(pnl, pnl, 0, 0))
    return Opportunity(30, "trend", .05, 2, 1, 50, {"base": pair})


@pytest.mark.parametrize("field,value,label", [
    ("edge", 0, "markov"), ("expected", 0, "ridge"), ("lower", -1, "uncertain"),
    ("sigma", 130, "garch"),
])
def test_full_pipeline_veto(field, value, label):
    blocked = replace(option(), **{field: value})
    assert reason(blocked, POLICIES["full"], 125, 1, 0, SAFE) == label
    assert reason(blocked, POLICIES["router"], 125, 1, 0, SAFE) == "submit"


def test_stress_and_order_control():
    high = Reserve((np.array([0., 100.]),))
    assert reason(option(), POLICIES["full"], 125, 1, 0, high) == "stress"
    acct = Account()
    first = option()
    much_better = replace(option(500), slot=90)
    tape = Session((first, much_better), SAFE)
    assert choose(tape, POLICIES["full"], acct, DAY, "base").net == 10
    assert choose(tape, POLICIES["cash"], acct, DAY, "base") == IDLE
    missed = Session((option(entry=30000), much_better), SAFE)
    assert choose(missed, POLICIES["full"], acct, DAY, "base") == IDLE


def test_lookahead_and_embargo():
    days = history_days()
    data = {d: bars(i % 3) for i, d in enumerate(days)}
    start = date(2023, 5, 1)
    train = fit_dates(days, start)
    assert train[-1] == date(2023, 4, 27)
    assert days[-2] == start
    before, meta = walk_forward(data, days[-2:])
    data[days[-1]] = bars(-3)
    data[date(2023, 4, 28)] = bars(-2)
    data[start][-1] = (180, 190, 179, 185)
    after, repeat = walk_forward(data, [start])
    assert meta == repeat
    a, b = before[start].options[0], after[start].options[0]
    assert (a.edge, a.expected, a.lower, a.sigma) == (b.edge, b.expected, b.lower, b.sigma)
    assert a.fills["base"][1].net != b.fills["base"][1].net
    with pytest.raises(ValueError):
        walk_forward({date(2024, 1, 2): bars()}, [])


def test_minimum_history_and_skip_bar():
    days = history_days()[:65]
    data = {d: bars(i % 2) for i, d in enumerate(days)}
    labels = {d: training_day(v)[0] for d, v in data.items()}
    with pytest.raises(ValueError):
        fit_models(data, labels, days[:30])
    models = fit_models(data, labels, days)
    x = bars()
    a = prepare_day(x, models, SAFE).options[0]
    x[29] = (100, 900, 90, 850)
    b = prepare_day(x, models, SAFE).options[0]
    assert a == b
    assert a.fills["base"][0].entry == 101 and a.fills["late"][0].entry == 100


def test_paired_replay_uses_the_account_clock():
    days = history_days()[:22]
    tape = [Session((option(600),), SAFE)] * 22
    result = replay(days, tape, POLICIES["full"])
    assert result["trades"] == 12 and result["wins"] == 2
    paths = np.asarray([replay(days, tape, POLICIES["full"], sample=list(range(22)))])
    summary = stress_stats(paths)
    assert summary["one_or_more"] == 1 and summary["eight_or_more"] == 0


def test_forecast_starts_after_the_gap():
    # A single large last shock. Explicitly forecast the skipped bar then 30 trade bars.
    prefix = [(100., 101., 100., 101.)]
    long_run = 4
    shock2 = (10000 * np.log(101/100)) ** 2
    next_variance = .92 * long_run + .08 * shock2
    total = 0.
    for _ in range(30):
        next_variance = .02 * long_run + .98 * next_variance
        total += next_variance
    assert garch_sigma(prefix, long_run) == pytest.approx(np.sqrt(total) * 101 * 2 / 10000)


def test_cost_matched_bootstrap_controls():
    values = {"router": np.full(20, 10), "router_double": np.full(20, -15),
              "full": np.full(20, 14), "full_double": np.full(20, -10)}
    paired = paired_ranges(values)
    assert paired["full"] == [4] * 5 and paired["full_double"] == [5] * 5


def test_simulated_trade_audit_matches_account():
    days = history_days()[:12]
    tape = [Session((option(),), SAFE)] * 12
    rows = []
    result = replay(days, tape, POLICIES["full"], audit=rows)
    assert result["pnl"] == sum(x["sim_net_usd"] for x in rows)
    assert len(rows) == result["trades"] == 12
    assert rows[0]["entry_label_et"] == "10:01"
    assert rows[0]["complete_window"] and not rows[-1]["complete_window"]
    assert rows[-1]["sim_equity_usd"] == 50120
    with pytest.raises(ValueError):
        replay(days, tape, POLICIES["full"], sample=list(range(12)), audit=[])
