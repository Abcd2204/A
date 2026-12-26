"""Offline regression tests using deterministic bars, independent of data providers."""

from datetime import date, timedelta

import numpy as np
import pytest

from scripts.linear_recovery import (
    MIN_HISTORY,
    Forecast,
    accepts,
    features,
    paired_interval,
    replay,
    walk_forward,
)


def recovery(i, final):
    bars = [(100, 102, 97, 99)] * 14 + [(99, 100, 90, 91 + i % 5)] * 15
    bars += [(92, 94, 90, 93)] * 31 + [(93, 106, 92, 100 + i % 7)] * 29
    bars += [(110, 111, 98, 105), (105, 109, 99, 105), (final, final, final, final)]
    return bars


def test_features_ignore_later_prices():
    a = recovery(3, 120)
    b = a[:89] + [(500, 510, 480, 500)] * 3
    assert features(a) == features(b)


def test_training_is_chronological_and_current_profit_is_hidden():
    dates = [date(2023, 1, 3) + timedelta(days=i) for i in range(MIN_HISTORY + 2)]
    days = {d: recovery(i, 102 + i % 8) for i, d in enumerate(dates)}
    before = walk_forward(dict(reversed(list(days.items()))))
    assert list(before) == dates[MIN_HISTORY:]
    assert before[dates[-2]].n == MIN_HISTORY
    days[dates[-2]] = recovery(MIN_HISTORY, 160)
    after = walk_forward(days)
    assert before[dates[-2]].predicted == after[dates[-2]].predicted
    assert before[dates[-2]].actual != after[dates[-2]].actual
    assert before[dates[-1]].mean != after[dates[-1]].mean
    with pytest.raises(ValueError, match="Holdout"):
        walk_forward({date(2024, 1, 1): recovery(0, 105)})


def test_filters_and_matched_opportunities():
    zero = Forecast(20, 6, 0, 100)
    assert accepts("matched", zero) and accepts("mean", zero)
    assert not accepts("ols", zero) and not accepts("matched", None)
    d = date(2025, 1, 2)
    data = {d: recovery(0, 114)}
    assert replay(data, [d], {}, "original")[0]["trades"] == 1
    assert replay(data, [d], {d: zero}, "ols")[0]["trades"] == 0
    positive = {d: Forecast(20, -1, 12, -100)}
    assert replay(data, [d], positive, "ols")[0]["pnl"] == 14
    assert replay(data, [d], positive, "ols", 2)[0]["pnl"] == 10


def test_paired_blocks_preserve_periods_and_partial_days():
    assert paired_interval([np.ones(22), -np.ones(14)], 25) == [8, 8]
