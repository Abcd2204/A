from datetime import date

import pytest

from data.validation import calendar
from prop.breakout import Candidate, grid, inspect, prepare, scan
from prop.vwap_replay import Policy, replay
from scripts.breakout_diagnostics import clock, envelope, labels, matched
from scripts.breakout_study import boot, explain, historical
from scripts.signal_viewer import build


def bars():
    return [(100., 101., 99., 100., 10.)] * 375


def signal(slot=30):
    x = bars()
    x[slot-2] = (100., 105., 99., 102., 23.)
    x[-1] = (110., 110., 109., 110., 10.)
    return x


def days():
    return [t.date() for t in calendar().sessions_in_range("2025-01-02", "2025-02-28")]


def test_clock_and_comparison_window():
    assert len(grid(375)) == 61 and len(grid(195)) == 25
    assert list(grid(375, 60)) == [30, 90, 150, 210, 270, 330]
    assert (clock(28), clock(330), clock(150)) == ("09:59", "15:01", "12:01")
    with pytest.raises(ValueError):
        grid(374)
    x = signal()
    x[7] = (100, 140, 99, 100, 10)
    s = inspect(x[:29], 30, [50]*20)
    assert s.prior_high == 101 and s.trigger.relative == 1.26
    x[8] = (100, 102, 99, 100, 10)
    assert inspect(x[:29], 30, [50]*20) is None


def test_first_failure_does_not_retry_or_leak():
    x = signal(35)
    x[33] = (100., 105., 99., 102., 10.)
    x[88] = (100., 106., 99., 104., 90.)
    histories = {35: [50]*20, 90: [50]*20}
    result = scan(x, histories)
    assert result[5].trigger.relative == 1 and result[60].trigger.slot == 90
    x[34:] = [(100., 5000., 90., 5000., 9000.)] * (375 - 34)
    assert scan(x, histories)[5] == result[5]
    assert inspect(x[5:34], 35, [50]*19).trigger.relative is None


def test_history_is_delayed_and_reset_after_gap():
    dates = days()
    data = {d: bars() for d in dates[:20]}
    data[dates[20]] = signal()
    data[dates[22]] = signal()
    book = prepare(data)
    assert book[dates[20]][5].evidence.baseline == 50
    assert book[dates[22]][5].evidence.prior_days == 0
    with pytest.raises(ValueError):
        prepare({date(2024, 4, 2): bars()})


def test_decisions_match_account_and_labels():
    dates = days()
    data = {d: bars() for d in dates[:20]}
    data.update({d: signal(35) for d in dates[20:30]})
    book = prepare(data)
    test = dates[20:30]
    grids = {s: [book[d][s] for d in test] for s in (5, 60)}
    rows, entries = historical(test, grids, set())
    assert len(entries) == 10
    assert rows["main"]["trades"] == 10 and rows["hourly"]["trades"] == 0
    assert rows["main"]["pnl"] == sum(t["net"] for t in entries) == 800.
    assert rows["unknown"]["trades"] == 0
    assert entries[0]["entry_et"] == "10:06" and entries[0]["decision_et"] == "10:04"
    assert labels(test, grids[5], data)["confirmed"]["mean_5_15_30"] == [-4]*3
    assert matched(test, grids[5], draws=4)["forced_picks"] == 10
    assert boot({"test": (test, grids)}, 10, 4)["difference"]["price"] == [0]*5
    assert envelope(data[test[0]], grids[5][0])["confirmed"] == 80.
    with pytest.raises(ValueError):
        replay(test, grids[5], Policy(), sample=list(range(10)), trace={})


def test_idle_and_explanation_without_network(tmp_path):
    item = Candidate(None, None)
    assert envelope(bars(), item)["confirmed"] == 0
    path = tmp_path / "test.csv"
    path.write_text("day,status\n2023-07-03,volume\n")
    assert "1.25" in explain(date(2023, 7, 3), path)["explanation"]
    with pytest.raises(ValueError):
        explain(date(2024, 1, 2), path)


def test_saved_signal_reports(tmp_path):
    trade = explain(date(2023, 7, 20))
    assert trade["entry_et"] == "11:06" and float(trade["net"]) == -104
    assert explain(date(2023, 8, 10))["status"] == "risk_or_capacity"
    assert explain(date(2023, 7, 12))["status"] == "volume"
    viewer = build(destination=tmp_path / "signals.html").read_text(encoding="utf8")
    assert "2023-07-20" in viewer and "__DECISIONS__" not in viewer
    assert viewer.count('"status":') == 248
    assert "<script src" not in viewer


def test_signal_viewer_escapes_script_data(tmp_path):
    source = tmp_path / "audit.csv"
    source.write_text("status,day\nfill,</script>\n")
    viewer = build(source, tmp_path / "index.html").read_text(encoding="utf8")
    assert viewer.count("</script>") == 1
