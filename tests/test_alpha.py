import json

import numpy as np
import pandas as pd
import pytest

from features import panel, features, order_flow, latent_regimes, join_fundamentals
from models import evaluate, MODELS, _dataset
from portfolio import allocate, compare, Limits, METHODS
from strategies import signals, pairs


@pytest.fixture(scope="module")
def history():
    rng = np.random.default_rng(55)
    index = pd.MultiIndex.from_product(
        [pd.bdate_range("2021-01-01", periods=250), ["SPY", "QQQ", "AAPL"]],
        names=["date", "symbol"],
    )
    df = index.to_frame(index=False)
    df["volume"] = rng.integers(100000, 200000, len(index))
    df["split"] = 1.0
    df["dividend"] = 0.0
    changes = rng.normal(0, 0.01, len(index))
    changes[180:300] *= 4
    df["close"] = 100 * np.exp(pd.Series(changes).groupby(df.symbol).cumsum())
    df["open"] = df.close * np.exp(rng.normal(0, 0.003, len(index)))
    return df


@pytest.mark.parametrize(
    "name", ["cash", "spy", "qqq", "sma", "momentum", "reversion", "rotation", "factor", "passive"]
)
def test_prefix_invariance(history, name):
    df = history[history.date < "2021-07-01"]
    short = signals(df, name, 20, True)
    long = signals(history, name, 20, True)
    pd.testing.assert_frame_equal(short, long.loc[short.index])
    assert (long.sum(axis=1) <= 1 + 1e-12).all() and (long.fillna(0) >= 0).all().all()
    assert long.isna().sum(axis=1).isin([0, 3]).all()
    if name == "rotation":
        assert (long.AAPL.fillna(0) == 0).all()
    if name in ("qqq", "spy"):
        assert long[name.upper()].iloc[0] == 1
        assert long.iloc[1:].isna().all().all()


def test_actions(history):
    df = history[history.symbol == "SPY"].iloc[:3].copy()
    df["split"] = [1.0, 2.0, 1.0]
    df["dividend"] = [0, 1, 0]
    df["open"] = [100.0, 49.0, 50.0]
    df["close"] = [100.0, 50.0, 51.0]
    p = panel(df)
    assert p.close.SPY.tolist() == pytest.approx([100, 102, 104.04])
    assert p.opening.SPY.tolist() == pytest.approx([100, 100, 100 * 50 / 49])
    with pytest.raises(ValueError):
        panel(history.iloc[1:])


def test_fundamentals(history):
    when = pd.to_datetime(["2021-02-01", "2021-04-01"], utc=True)
    r = pd.DataFrame(
        {"available_at": when, "symbol": "SPY", "value": [0.1, 0.2], "quality": [0.2, 0.4]}
    )
    d = pd.DataFrame({"decision_at": when, "symbol": "SPY"})
    selected = join_fundamentals(d, r)
    assert pd.isna(selected.value.iloc[0])
    assert selected.value.iloc[1] == 0.1
    future = signals(history, "factor", releases=r)
    assert not future.QQQ.fillna(0).any()
    with pytest.raises(ValueError):
        join_fundamentals(d, r.assign(available_at=when.tz_localize(None)))
    peers = dict(SPY="ETF", QQQ="ETF", AAPL="tech")
    assert not signals(history, "momentum", sectors=peers).AAPL.fillna(0).any()


def test_pair(history):
    result = pairs(history, "QQQ", "SPY")
    assert result["research_only"] and 0 <= result["cointegration_p"] <= 1
    with pytest.raises(ValueError):
        pairs(history, "SPY", "SPY")


def test_tick_features_and_trade_causality():
    t = pd.Timestamp("2025-05-05T16:00Z")
    quote = pd.DataFrame([dict(symbol="SPY", timestamp=t, bid=99, ask=101, bid_size=3, ask_size=1)])
    trades = pd.DataFrame(
        dict(
            symbol="SPY",
            timestamp=[t, t + pd.Timedelta("0.5s"), t + pd.Timedelta("2s")],
            price=100.5,
            size=7,
        )
    )
    values = order_flow(quote, trades)
    assert pd.isna(values.mid.iloc[0]) and pd.isna(values.mid.iloc[2])
    assert values.signed_volume.iloc[1] == 7
    assert values.microprice.iloc[1] == 100.5 and values.imbalance.iloc[1] == 0.5
    with pytest.raises(ValueError):
        order_flow(quote.assign(bid=102), trades)


def test_regime_no_smoothing(history):
    split = history.date.unique()[180]
    a = latent_regimes(panel(history), split)
    b = latent_regimes(panel(history.iloc[:-30]), split)
    pd.testing.assert_frame_equal(a.iloc[:-10], b)
    assert a.high_vol_probability.between(0, 1).all()


def test_features_and_label_offset(history):
    df = history.assign(vwap=history.close * 0.99, spread=0.02, imbalance=0.1)
    f = features(panel(df))
    assert f["vwap_deviation"].SPY.iloc[10] == pytest.approx(1 / 0.99 - 1)
    assert "imbalance" in f and "spread" in f
    labels = _dataset(df, 3, 0.001, "net")
    o = df.pivot(index="date", columns="symbol", values="open")
    assert labels.loc[(o.index[50], "SPY"), "target"] == pytest.approx(
        o.SPY.iloc[54] / o.SPY.iloc[51] * (0.999 / 1.001) - 1
    )
    assert labels.index.get_level_values("date").max() == o.index[-5]


@pytest.mark.parametrize("name", MODELS)
def test_walk_forward_and_resume(history, name, tmp_path):
    kwargs = dict(
        model=name,
        objective="probability" if name == "logistic" else "net",
        folds=2,
        artifact_dir=tmp_path,
    )
    result = evaluate(history, **kwargs)
    assert not result["deployment_allowed"]
    json.dumps(result, allow_nan=False)
    assert result == evaluate(history, **kwargs)
    dates = pd.Index(history.date.unique())
    for fold in result["folds"]:
        assert dates.get_loc(fold["test_first"]) - dates.get_loc(fold["calibration_last"]) >= 9
        assert dates.get_loc(fold["calibration_first"]) - dates.get_loc(fold["train_last"]) >= 9
        assert np.isfinite(fold["prediction_drift"])


@pytest.mark.parametrize("objective", ["risk_adjusted", "volatility", "downside"])
def test_objectives(history, objective, tmp_path):
    report = evaluate(history, objective=objective, artifact_dir=tmp_path)
    assert np.isfinite(report["improvement"])


def test_train_only(history, tmp_path):
    report = evaluate(history, artifact_dir=tmp_path)
    modified = history.copy()
    modified.loc[modified.date > report["folds"][0]["test_last"], "close"] *= 2
    new = evaluate(modified, artifact_dir=tmp_path)
    assert new["folds"][0]["model_sha256"] == report["folds"][0]["model_sha256"]
    with pytest.raises(ValueError):
        evaluate(history.iloc[:100], artifact_dir=tmp_path)


def test_sleeve_constraints(history):
    returns = panel(history).returns.dropna()
    pos = pd.DataFrame([[1, 0], [0.5, 0.4], [0, 1]], columns=["A", "B"], index=returns.columns)
    old = pd.Series(0.02, index=returns.columns)
    limits = Limits(position=0.09, buying_power=0.08, turnover=0.1, strategy=0.06, sector=0.12)
    weights = compare(returns, holdings=pos, current=old, limits=limits)
    assert list(weights.columns) == list(METHODS)
    for name, w in weights.items():
        assert (w >= 0).all() and w.max() <= 0.06 + 1e-8
        assert (w - old).clip(lower=0).sum() <= 0.08 + 1e-8
        assert (w - old).abs().sum() <= 0.1 + 1e-8
        exposures = w @ pos
        assert exposures.max() <= 0.09 + 1e-8 and exposures.sum() <= 0.12 + 1e-8
    with pytest.raises(ValueError):
        allocate(returns, current=old, limits=Limits(reserve=1, turnover=0))
    with pytest.raises(ValueError):
        allocate(returns.iloc[::-1])


def test_rebalance_turnover_on_changed_holdings(history):
    returns = panel(history).returns.dropna()
    w = pd.Series(0.1, index=returns.columns)
    pos = pd.DataFrame([[1, 0], [1, 0], [1, 0]], columns=["A", "B"], index=w.index)
    actual = pd.Series({"A": 0.0, "B": 0.3})
    with pytest.raises(ValueError, match="infeasible"):
        allocate(returns, current=w, holdings=pos, actual=actual, limits=Limits(turnover=0.1))
    out = allocate(returns, current=w, holdings=pos, actual=actual, limits=Limits(turnover=0.4))
    assert (out @ pos - actual).abs().sum() <= 0.4 + 1e-8


def test_classifier_and_damaged_checkpoint(history, tmp_path):
    opts = dict(model="ensemble", objective="probability", folds=2, artifact_dir=tmp_path)
    stats = evaluate(history, **opts)
    checkpoint = tmp_path / stats["version"] / "fold-0.joblib"
    checkpoint.write_text("damaged")
    assert evaluate(history, **opts) == stats
    assert stats["metric"] == "Brier"
    assert 0 <= stats["error"] <= 1
    with pytest.raises(ValueError):
        evaluate(history, "ridge", "probability", artifact_dir=tmp_path)
