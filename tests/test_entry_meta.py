from datetime import date
import json
from pathlib import Path

import pytest

from data.validation import calendar
from prop.entry_meta import COLUMNS, Forecast, Observation, filters, forecast, walk
from scripts.breakout_diagnostics import matched
from scripts.entry_audit import read, review, saved
from scripts.entry_scoring import audit, delta, scoring
from scripts.entry_study import boot, historical, tapes


def fixture():
    dates = [t.date() for t in calendar().sessions_in_range("2023-06-20", "2023-09-14")]
    data = {}
    for i, day in enumerate(dates[:56]):
        bars = [(100., 101., 99., 100., 10.)] * 375
        bars[28] = (100., 103., 99., 102., 23. + i % 3)
        price = 115. if i % 2 else 95.
        bars[-1] = (price, price, price, price, 10.)
        data[day] = bars
    assert len(data) == 56
    return data


def test_calculation_is_forward_only_and_resets_after_missing_sessions():
    data = fixture()
    days = list(data)
    book, signals = walk(data)
    assert signals[days[50]].history_n == 29 and not signals[days[50]].scores
    current = days[51]
    assert signals[current].history_n == 30
    assert signals[current].last_train == days[49]
    assert signals[current].scores["mean"].probability == .5
    # Alter both the embargoed label and every bar after the decision.
    changed = {d: bars.copy() for d, bars in data.items() if d <= current}
    changed[days[50]][-1] = (199., 199., 199., 199., 10.)
    changed[current][29:] = [(51., 54., 50., 51., 1000.)] * 346
    new_book, new_signals = walk(changed)
    assert new_signals[current] == signals[current]
    assert new_book[current].reclaim.fills != book[current].reclaim.fills
    del changed[days[49]]
    assert walk(changed)[1][current].history_n == 0
    with pytest.raises(ValueError):
        walk({date(2024, 2, 1): data[current]})


def test_class_support_and_stability_are_mandatory():
    x = (1., .1, 0., .5, 1.)
    history = [Observation(date(2025, 2, 3), x, 1.)] * 50
    assert not forecast(history, x)
    assert not Forecast(.9, -.1, 5).accept
    assert not Forecast(.2, .1, 3).accept
    assert Forecast(.6, .1, 4).accept
    flat = [(10., 10., 10., 10.)] * 29
    slope, up, volatility = filters(flat, 10.)
    assert slope == 0 and up == .5 and volatility > 0
    with pytest.raises(ValueError):
        filters(flat[1:], 10.)


def test_ready_controls_and_unverified_account():
    data = fixture()
    days = list(data)[-10:]
    book, signals = walk(data)
    choices = tapes(days, book, signals)
    rows, trades, traces = historical(days, choices, set())
    assert rows["price"]["trades"] == 10
    assert rows["ready_price"]["trades"] == 5
    assert rows["unknown"]["trades"] == 0
    assert rows["meta"]["trades"] <= 5
    assert all(set(signals[d].scores) == set(COLUMNS) for d in days[-5:])
    report = scoring(days, book, signals)
    assert report["predictions"] == 5 and 0 <= report["meta"]["brier"] <= 1
    entries = list(audit(days, book, signals, trades, traces["meta"]))
    assert entries[0]["status"] == "training"
    assert sum(e["net"] for e in entries) == rows["meta"]["pnl"]
    sim = boot({"test": (days, choices)}, 10, draws=3)
    assert sim["difference"]["cash"] == [rows["meta"]["pnl"]]*5
    assert matched(days, choices["ready"], chosen=[False]*10)["status"] == "no eligible signals"
    with pytest.raises(ValueError):
        matched(days, choices["ready"], chosen=[True])


def test_attribution_distinguishes_skips_and_sizing():
    old = [{"day": str(i), "net": p} for i, p in enumerate([-20, 30, -5])]
    new = [{"day": "2", "net": -10}, {"day": "3", "net": 80}]
    r = delta(old, new)
    assert r["loss_saved"] == 20 and r["gain_given_up"] == 30
    assert r["new_net"] == 80 and r["common_sizing_delta"] == -5


def test_check_archive_and_reject_future_dates():
    counts = saved()
    assert sum(x["predictions"] for x in counts.values()) == 116
    rows = read("entries-v1.csv")
    r = next(r for r in rows if r["p_win"])
    r["train_through"] = r["day"]
    summary = json.loads(Path("experiments/entries-v1.json").read_text(encoding="utf8"))
    with pytest.raises(ValueError, match="Training date"):
        review(rows, read("breakout-v1.csv"), summary)
