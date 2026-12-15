import json

import numpy as np
import pandas as pd
import pytest
from pydantic import ValidationError

from prop import Evidence, Rules, compare, max_swing_screen
from prop.engine import prepare, simulate
from prop.report import _blocks
from prop.rules import CONFIG


def spec(**kwargs):
    return Rules(**(Rules.load().model_dump() | kwargs))


def series(values):
    return pd.Series(values, index=pd.bdate_range("2020-01-02", periods=len(values)))


def replay(values, events=None, **settings):
    ret = series(values)
    rules = spec(**settings)
    ev = None if events is None else pd.DataFrame(events, index=ret.index)
    return simulate(prepare(ret, ev, rules), rules)


def test_pass_resets_balance_and_fees_are_external():
    result = replay([0.01] * 8 + [0.01] * 21, trailing_drawdown_usd=None)
    assert result.pass_session == 8
    assert result.withdrawals == 1
    assert result.payouts.sum() == 700
    assert result.payouts[-1] == 700
    assert result.evaluation_cost == 115
    assert result.fees.sum() == 100 + 2 * 15 + 5


def test_failed_evaluation_resets_are_bounded_and_billed():
    result = replay([-0.02, -0.02, -0.02], max_resets=1)
    assert result.termination == "daily_loss"
    assert result.stop_session == 2
    assert result.resets == 1
    assert result.evaluation_cost == 195
    assert result.fees.tolist() == [115, 80, 0]
    assert result.breaches == ["daily_loss", "daily_loss"]


def test_funded_failure_never_restarts():
    result = replay([0.01] * 8 + [-0.03, 0.01], max_resets=2)
    assert result.pass_session == 8
    assert result.stop_session == 9 and result.resets == 0
    assert result.payouts.sum() == 0


def test_trailing_drawdown_withdrawal_does_not_reduce_high_water_mark():
    result = replay([0.01] * 29 + [-0.011, -0.009])
    assert result.payouts.sum() == pytest.approx(400 * 0.7)
    assert result.termination == "drawdown"


def test_evaluation_deadline_consistency_and_flat_gate():
    result = replay([0.09, 0, 0, 0, 0.01], maximum_evaluation_sessions=5)
    assert result.termination == "deadline"
    result = replay([0.09, 0, 0, 0, 0.01], max_best_day_fraction=1.0, maximum_evaluation_sessions=5)
    assert result.termination == "deadline"  # only two active sessions
    result = replay([0.01] * 9, events={"overnight": [True] * 8 + [False]}, require_flat=True)
    assert result.pass_session == 9


def test_no_trade_no_withdrawal_no_income_at_zero_fx_cost():
    report = compare(series([0.0] * 40), paths=5, horizon=42, block=5, fx_bps=0)
    assert report["pass_probability"] == report["payout_probability"] == 0
    assert report["termination_probability"] == 0
    assert report["awaiting_evaluation_at_horizon_probability"] == 1
    assert report["mean_sessions_to_pass_if_passed"] is None
    assert report["expected_net_payout_usd"] == -130
    assert report["decision"] == "The programme is not economically viable."
    assert report["monthly"]["target_probability"] == {"1000": 0, "3000": 0, "5000": 0}
    assert report["personal"]["10000"]["mean_net_hkd"] == 0
    assert report["personal"]["50000"]["annualized_cashflow_ratio"] is None


def test_aligned_reproducible_paths_and_monthly_fx():
    ret = series([0.01, -0.01, 0.002, 0.001, -0.002] * 20)
    events = pd.DataFrame({"orders": 1, "overnight": False}, index=ret.index)
    a = compare(ret, paths=50, events=events)
    b = compare(ret, paths=50, events=events)
    assert a == b
    assert len(a["personal"]) == 5
    json.dumps(a, allow_nan=False)
    assert a["initial_loss_budget_usd"] == 600
    assert a["expected_net_payout_hkd"] == pytest.approx(
        -a["expected_total_fees_usd"] * 7.8 / (1 - 0.0025)
    )
    idle = compare(series([0.0] * 21), paths=2, horizon=21, fx_bps=25)
    assert idle["personal"]["10000"]["mean_net_hkd"] == pytest.approx(10000 * (0.9975**2 - 1))


def test_block_resampling_keeps_sessions_in_order():
    idx = _blocks(np.random.default_rng(6), 100, 12, 123, 10)
    assert idx.shape == (12, 123)
    assert np.all(np.diff(idx[:, :120].reshape(-1, 10)) == 1)
    assert idx.min() >= 0 and idx.max() < 100


def test_drawdown_modes_and_intraday_sequence():
    observed = {"marks": [[0.05, -0.01]]}
    assert replay([0.005], observed).termination is None
    assert replay([0.005], observed, drawdown_check="intraday").termination == "drawdown"
    assert (
        replay([0.005], {"marks": [[-0.01, 0.05]]}, drawdown_check="intraday").termination is None
    )
    assert replay([0.005], {"marks": [[-0.02]]}, daily_check="intraday").termination == "daily_loss"
    assert replay([-0.08], daily_loss_usd=900, trailing_drawdown_usd=None).termination == "drawdown"


@pytest.mark.parametrize(
    "settings,events,reason",
    [
        ({"allow_weekend": False}, {"weekend": True}, "weekend"),
        ({"allow_overnight": False}, {"overnight": True}, "overnight"),
        ({"allow_news": False}, {"news_trade": True}, "news"),
        ({"max_orders_per_session": 2}, {"orders": 3}, "frequency"),
        ({"daily_check": "intraday"}, {"marks": [[-0.05]]}, "daily_loss"),
    ],
)
def test_event_restrictions_fail_closed(settings, events, reason):
    with pytest.raises(ValueError, match="Missing required"):
        replay([0.0], **settings)
    assert replay([0.0], events, **settings).termination == reason


def test_invalid_rule_and_event_inputs():
    with pytest.raises(ValidationError):
        spec(trader_share=1.01)
    with pytest.raises(ValidationError):
        spec(live=True)
    with pytest.raises(ValidationError):
        Rules.load(CONFIG / "trade-the-pool-max-swing-v1.json")
    with pytest.raises(ValueError):
        replay([0.0], {"overnight": "false"})
    with pytest.raises(ValueError):
        replay([0.0], {"orders": -1})
    with pytest.raises(ValueError):
        replay([0.0], {"marks": [[np.nan]]}, daily_check="intraday")
    with pytest.raises(ValueError):
        replay([np.inf])
    with pytest.raises(ValueError):
        compare(series([0.01] * 10).iloc[::-1])
    with pytest.raises(ValueError):
        compare(series([0.01] * 10), paths=5_001)
    with pytest.raises(ValueError):
        compare(series([0.01] * 10), events=pd.DataFrame())


def test_official_programme_cannot_be_promoted():
    evidence = Evidence(
        stage="funded",
        calendar_days=10,
        positions=10,
        valid_profit_usd=300,
        best_position_usd=250,
        flat=False,
        shortest_add_to_reduction_seconds=20,
        smallest_win_per_share_usd=0.08,
    )
    result = max_swing_screen(evidence)
    assert result["probabilities"] is None
    assert result["status"] == "UNVERIFIED"
    assert len(result["potential_blockers"]) == 5


def test_canceled_orders_do_not_count_toward_minimum_when_trade_flags_supplied():
    result = replay([0.01] * 8, {"orders": 3, "traded": [True] * 2 + [False] * 6})
    assert result.pass_session is None


def test_cli_replay_with_intraday_marks(tmp_path, capsys):
    from prop.__main__ import main

    rules = tmp_path / "rules.json"
    rules.write_text(spec(daily_check="intraday").model_dump_json())
    csv = tmp_path / "sessions.csv"
    df = pd.DataFrame(
        {"net_return": series([0.0] * 30), "orders": 1, "traded": True, "marks": "[-0.021,0.01]"}
    )
    df.to_csv(csv, index_label="date")
    main(["--input", str(csv), "--rules", str(rules), "--paths", "10"])
    report = json.loads(capsys.readouterr().out)
    assert report["termination_probability"] == 1
    assert report["terminations"] == {"daily_loss": 10}
    assert report["expected_net_payout_usd"] == pytest.approx(-115 / 0.9975)
    assert report["historical_replay"]["stop_session"] == 1
