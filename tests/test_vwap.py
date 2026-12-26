"""Offline tests for the MNQ research screen. No broker access."""
from datetime import date

import pytest

from data.validation import sessions
from prop.cycles import Account, IDLE, Outcome
from prop.mnq_risk import Capacity, filled_path, risk_budget, size
from prop.vwap_reclaim import (
    Session, Ticket, Trigger, decide, prepare, quarter, reclaimed, vwap,
)
from prop.vwap_replay import Policy, execute, metrics, replay, select
from scripts.vwap_study import ceilings, plans, matched_control


DAY = date(2025, 1, 2)


def bars(n=375):
    rows = [(100, 101, 99, 100, 10)] * n
    rows[23] = (100, 100, 95, 96, 10)
    rows[27:29] = [(100, 103, 99, 102, 10)] * 2
    return rows


def record(gain=15, width=10., price=25000., vol=1.25):
    one = Outcome(gain, gain, 0, 0)
    ticket = Ticket(Trigger(30, width, vol), {(1, 0): (price, one)})
    return Session(ticket, None, ticket, (10., 50., 50., 8., 40., 40.), .5)


@pytest.mark.parametrize("width,qty", [(10,5), (13.75,3), (20,2), (40,1), (60.5,1), (61,0)])
def test_integer_risk_bound(width, qty):
    assert size(width, 125, mode="adaptive") == qty
    assert (2*width+4)*qty <= 125 < (2*width+4)*(qty+1)
    assert size(width, 125, mode="single") == min(1, qty)


def test_capacity_and_default_deny():
    assert size(10, 125) == 0
    assert size(10, 125, capacity=Capacity(700, 100, 300, 4)) == 2
    assert size(10, 125, capacity=Capacity(399, 100, 300, 4)) == 0
    assert size(10, 125, capacity=Capacity(700, 100, 300, 1)) == 1
    assert size(10, 125, 2, mode="adaptive") == 4
    assert size(10, 125, mode="adaptive", impact=True) == 4
    with pytest.raises(ValueError):
        Capacity(100, 0, 0, 1)
    with pytest.raises(ValueError):
        size(10, 126, mode="adaptive")


def test_mark_to_market_partial_and_gap():
    one = Outcome(-105, 50, -105, 155)
    assert filled_path(one, 5, 2) == Outcome(-210, 100, -210, 310)
    assert filled_path(one, 5, 0) == IDLE
    assert filled_path(one, 4, 4, 3) == Outcome(-432, 188, -432, 620)
    with pytest.raises(ValueError):
        filled_path(one, 2, 3)
    account = Account()
    account.settle(DAY, filled_path(Outcome(-404, 0, -404, 404), 5, 5))
    assert account.breached and account.worst == 2020


def test_headroom_not_reset_within_week():
    account = Account()
    account.settle(DAY, Outcome(-720, 0, -720, 720))
    assert risk_budget(account, date(2025, 1, 3)) == pytest.approx(30.)
    assert risk_budget(account, date(2025, 1, 6)) > 120
    account.settle(date(2025, 1, 6), Outcome(-760, 0, -760, 760))
    assert risk_budget(account, date(2025, 1, 13)) == pytest.approx(20.)
    assert risk_budget(account, date(2025, 2, 3)) == pytest.approx(60.65)


def test_causal_vwap_and_same_clock_volume():
    values = [(1, 1, 1, 1, 3), (3, 3, 3, 3, 1)]
    assert vwap(values) == [1., 1.5]
    with pytest.raises(ValueError):
        vwap([(1, 1, 1, 1, 0)])
    assert not reclaimed([1]*10, [1]*10)
    rows = bars()
    first, _ = decide(rows, {30: [40.]*20})
    assert first == Trigger(30, 10., 1.25)
    rows[29:] = [(200, 300, 150, 260, 1000)] * (len(rows)-29)
    assert decide(rows, {30: [40.]*20})[0] == first


def test_clock_warmup_resets_and_holdout():
    days = [s.date() for s in sessions("2023-01-03", "2023-02-28")]
    keys = days[:21] + days[22:24]
    book = prepare({d: bars() for d in keys})
    assert book[keys[19]].reclaim.trigger.relative is None
    assert book[keys[20]].reclaim.trigger.relative == 1.
    assert book[keys[21]].reclaim.trigger.relative is None
    assert quarter(date(2023,3,10)) != quarter(date(2023,3,13))
    assert [t.slot for t in decide(bars(195), {})[1]] == [30, 90, 150]
    with pytest.raises(ValueError):
        prepare({date(2024,1,2): bars()})


def test_no_second_chance_after_rejection():
    t = record(vol=1.24)
    assert select(t, Policy())[1] == "volume"
    assert select(t, Policy(threshold=0))[1] == "ready"
    assert select(record(vol=None), Policy(threshold=0))[1] == "warmup"
    acct = Account()
    assert execute(acct, DAY, t.reclaim, Policy(mode="legacy"))[1] == "legacy_cap"
    assert execute(acct, DAY, t.reclaim, Policy(mode="funded"))[1] == "unverified"
    assert execute(acct, DAY, t.reclaim, Policy())[0].net == 75


def test_exact_cycles_and_scaling():
    days = [s.date() for s in sessions("2025-01-02", "2025-02-28")][:21]
    tape = [record(gain=100)] * len(days)
    row, ledger = replay(days, tape, Policy())
    assert row["wins"] == 2 and row["block_pnl"] == [3000, 3000]
    assert row["trades"] == 13 and row["contracts"] == 65
    assert all(x["planned"] <= x["budget"] for x in ledger)
    assert row["peak_leverage"] == 5.0
    matched, _ = replay(days, tape, Policy(mode="single"))
    assert matched["pnl"] == 2100 and matched["wins"] == 0
    assert ceilings(tape)["main"]["upper"] == [500., 500.]


def test_study_controls_and_no_data_evidence():
    days = [s.date() for s in sessions("2025-01-02", "2025-01-31")]
    tape = [record()] * len(days)
    skipped, _ = replay(days, tape, Policy(skip_events=True), set(days))
    assert skipped["counts"] == {"event":len(days)}
    row, log = replay(days, tape, plans()["unverified"])
    assert not log and row["contracts"] == 0
    stats = metrics(row, log, days, row["daily"])
    assert stats["sharpe"] is None and stats["expectancy"] is None
    assert len(plans()) == 39


def test_rejected_account_has_no_survival_ratios():
    assert metrics({"breached":True, "days":7}, [], [], []) == {
        "status":"terminated", "days_until_breach":7,
    }


def test_stratified_placebo_respects_eligibility():
    days = [s.date() for s in sessions("2025-01-02", "2025-01-06")]
    tape = [record(gain=5), record(gain=200, vol=.9), record(vol=None)]
    result = matched_control(days, tape)
    assert result["median_trades"] == 1 and result["median_lots"] == 5
    assert result["distinct_pnl"] == 2
    assert "no eligible" in matched_control(days, [record(vol=None)]*3)["status"]


def test_delayed_bound_and_partial_fill_are_distinct():
    tape = [record()] * 10
    assert ceilings(tape)["main_late"]["upper"] == [400.]
    assert filled_path(Outcome(20, 30, -10, 20), 5, 3).net == 60
