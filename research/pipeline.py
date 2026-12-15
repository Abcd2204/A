"""Bounded strategy research, separate development and once-only final replay."""

import json
import numpy as np
import pandas as pd
from data import synthetic, validate
from . import Run, VERDICT
from .registry import code_hash, digest, dump, seal, trial, reserve_dates, trial_count
from .statistics import bootstrap, returns, summarize, selection_risk


def dataset(config: Run, path=None):
    symbols = sorted(set(config.symbols) | {"SPY"})
    if path is None:
        return synthetic(symbols, str(config.start), str(config.end))
    from data.storage import load_daily

    df = load_daily(path)
    panel = df.loc[
        df.symbol.isin(symbols)
        & df.date.between(pd.Timestamp(config.start), pd.Timestamp(config.end))
    ]
    validate(panel, config.start, config.end, symbols)
    return panel


def data_hash(df):
    return digest(
        dump([list(df.columns), df.attrs]).encode()
        + pd.util.hash_pandas_object(df, index=False).values.tobytes()
    )


def calculate(config, df, first):
    from backtesting import replay, passive
    from strategies import signals

    # Generate on expanding history, but always start the scored portfolio flat.
    frame = df.loc[df.date >= first]
    spy = df[df.symbol == "SPY"]
    bench = signals(spy, "passive", 60).loc[first:]
    args = (config.usd, config.cost_bps, config.latency)
    benchmark = replay(frame[frame.symbol == "SPY"], bench, *args)
    if config.strategy in ("spy", "qqq"):
        result = passive(frame, config.strategy.upper(), *args)
    elif config.strategy == "passive":
        result = benchmark
    else:
        selected = df.loc[df.symbol.isin(config.symbols)]
        targets = signals(selected, config.strategy, config.lookback, config.regime)
        result = replay(selected.loc[selected.date >= first], targets.loc[first:], *args)
    metrics, daily, monthly = summarize(result, benchmark, config.usd)
    close = frame[frame.date == frame.date.max()].set_index("symbol").close
    return dict(
        metrics=metrics,
        daily=json.loads(daily.to_json(orient="records", double_precision=12)),
        monthly=monthly,
        orders=result.orders,
        trades=result.trades,
        positions=result.positions,
        average_weights=result.average_weights,
        allocations={k: v * close[k] for k, v in result.positions.items()},
        verdict=VERDICT,
    )


def backtest(config, df=None, first=None, phase="exploratory"):
    df = dataset(config) if df is None else df
    if phase == "exploratory" and df.attrs.get("source") != "synthetic":
        raise ValueError("Use chronological evaluation for non-fixture datasets")
    first = df.date.min() if first is None else first
    cfg = config.model_dump(mode="json")
    meta = dict(phase=phase, score_from=str(first.date()), dataset=data_hash(df), code=code_hash())
    fp = digest(dump([cfg, meta]).encode())
    return trial(df.attrs["source"], cfg, fp, lambda: meta | calculate(config, df, first))


def split(df):
    dates = df.date.unique()
    if len(dates) < 300:
        raise ValueError("Chronological study requires >=300 sessions")
    start, final = dates[len(dates) // 2], dates[len(dates) * 4 // 5]
    if df.attrs["source"] != "synthetic":
        reserve_dates(dates[0], final, dates[-1])
    return df[df.date < final], start, final


def final(config, df, consume=False):
    _, _, first = split(df)
    key = data_hash(df) if df.attrs["source"] == "synthetic" else "history:" + str(first.date())
    seal(
        key,
        digest(dump([data_hash(df), code_hash(), config.model_dump(mode="json")]).encode()),
        consume,
    )
    if consume:
        return backtest(config, df, first, "final")
    return {"frozen": True, "first_session": str(first.date()), "verdict": VERDICT}


def safe_mean(series):
    return float(series.mean()) if len(series) else None


def study(config, df, robust=False):
    dev, start, _ = split(df)
    if robust:
        if config.cost_bps > 50 or config.cost_bps <= 0 or config.latency >= 5:
            raise ValueError("Stress requires 0 < cost <= 50 bps and latency <5")
        grid = {
            "base": config,
            "double_cost": config.variant(cost_bps=config.cost_bps * 2),
            "lag": config.variant(latency=config.latency + 1),
            "short": config.variant(lookback=max(5, int(config.lookback * 0.75))),
            "long": config.variant(lookback=min(252, int(config.lookback * 1.25))),
            "regime_toggle": config.variant(regime=not config.regime),
        }
    else:
        grid = {
            name: config.variant(strategy=name)
            for name in [
                "cash",
                "sma",
                "spy",
                "passive",
                "qqq",
                "momentum",
                "reversion",
                "rotation",
                "factor",
            ]
            if name != "qqq" or "QQQ" in config.symbols
        }
    runs = {key: backtest(value, dev, start, "validation") for key, value in grid.items()}
    rows = {k: dict(id=v["id"], metrics=v["metrics"]) for k, v in runs.items()}
    output = dict(
        source=df.attrs["source"],
        verdict=VERDICT,
        trials=rows,
        validation_start=str(start.date()),
        validation_end=str(dev.date.max().date()),
    )
    series = pd.DataFrame({k: returns(v) for k, v in runs.items()})
    output["correlation"] = json.loads(series.corr().to_json())
    if not robust:
        from portfolio import compare

        sleeves = series[["sma", "momentum", "reversion", "rotation", "factor"]]
        output["selection_risk"] = selection_risk(sleeves)
        output["end_of_validation_allocations"] = compare(sleeves).to_dict()
    if robust:
        r = series.base
        count = max(15, trial_count()) if df.attrs["source"] != "synthetic" else 15
        stats = bootstrap(r, trials=count)
        stats["family_size"] = count
        stats["sensitivity"] = {
            str(k): bootstrap(r, trials=count, block=k)["annualized_mean_ci95"] for k in (5, 20)
        }
        from features import panel, regimes

        regime = regimes(panel(dev)).shift(1).reindex(r.index)
        output["regimes"] = {
            k: dict(sessions=int(regime[k].sum()), mean_return=safe_mean(r[regime[k]]))
            for k in ["bull", "bear", "range", "liquidity_stress", "high_vol"]
        }
        exit_weeks = {
            pd.Timestamp(t["date"]).to_period("W")
            for t in runs["base"]["trades"]
            if t["side"] == "sell"
        }
        output["bootstrap"] = stats
        m = rows["base"]["metrics"]

        def meets(k, t):
            return m[k] is not None and m[k] >= t

        output["checks"] = {
            "historical": df.attrs["source"] == "alpaca-iex",
            "sample": len(r) >= 504 and m["closed_fills"] >= 100 and len(exit_weeks) >= 52,
            "net_positive": m["hkd_return_after_fx"] > 0,
            "sharpe": meets("sharpe", 1),
            "sortino": meets("sortino", 1.5),
            "profit_factor": meets("profit_factor", 1.3),
            "drawdown": m["max_drawdown"] <= 0.1,
            "stress": all(
                rows[k]["metrics"]["hkd_return_after_fx"] > 0
                for k in ["double_cost", "lag", "short", "long"]
            ),
            "corrected": stats["bonferroni_p"] < 0.05,
            "beats_matched": m["matched_excess"] > 0,
        }
        output["screen"] = "REVIEW ONLY" if all(output["checks"].values()) else "REJECT"
        output["sequential_blocks"] = [
            float(np.prod(1 + chunk) - 1) for chunk in np.array_split(r.to_numpy(), 3)
        ]
    return output
