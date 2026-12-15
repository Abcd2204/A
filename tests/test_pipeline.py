import pytest
from research import DEFAULTS, Run
from research.pipeline import dataset, final, backtest, study, split
from research.registry import history, trial


@pytest.fixture
def config(tmp_path, monkeypatch):
    monkeypatch.setenv("QF_HOME", str(tmp_path))
    return Run(**(DEFAULTS | dict(end="2021-12-31")))


def test_immutability(config):
    df = dataset(config)
    dev, first, last = split(df)
    assert dev.date.max() < last
    r = backtest(config, dev, first, "validation")
    assert r["id"] == backtest(config, dev, first, "validation")["id"]
    assert r["daily"][0]["date"] == str(first.date())
    assert all(t["date"] > t["asof"] for t in r["trades"])
    assert r["metrics"]["total_return"] <= r["metrics"]["gross_return"]
    assert r["source"] == "synthetic"
    with pytest.raises(ValueError):
        final(config, df, True)
    final(config, df)
    with pytest.raises(ValueError):
        final(config.variant(lookback=42), df, True)
    assert final(config, df, True)["phase"] == "final"
    with pytest.raises(ValueError):
        final(config, df, True)


def test_registry_failures(config):
    with pytest.raises(ZeroDivisionError):
        trial("test", {}, "a", lambda: 1 / 0)
    assert history()[0]["error"] == "ZeroDivisionError"


def test_cash(config):
    r = backtest(config.variant(strategy="cash"))
    assert not r["trades"] and r["metrics"]["sharpe"] is None
    assert r["metrics"]["total_return"] == 0
    assert r["metrics"]["hkd_return_after_fx"] < 0


def test_screen(config):
    out = study(config, dataset(config), True)
    assert out["screen"] == "REJECT"
    assert not out["checks"]["historical"]
    assert len(out["trials"]) == 6


def test_historical_holdout_spans_sources(config):
    df = dataset(config)
    df.attrs["source"] = "csv"
    _, _, start = split(df)
    final(config, df)
    alt = df[df.symbol != "QQQ"].copy()
    alt.attrs["source"] = "alpaca-iex"
    assert split(alt)[2] == start
    with pytest.raises(ValueError):
        final(config, alt)
    with pytest.raises(ValueError):
        split(alt[alt.date != alt.date.max()])
