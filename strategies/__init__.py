"""Daily targets, never orders. Unallocated capital stays in cash."""

import numpy as np
import pandas as pd

from features import panel, regimes
from . import etf_rotation, factor_models, mean_reversion, momentum
from .statistical_arbitrage import pairs as pairs

RANKERS = {
    "momentum": momentum.rank,
    "reversion": mean_reversion.rank,
    "rotation": etf_rotation.rank,
    "factor": factor_models.rank,
}


def signals(
    df: pd.DataFrame,
    name: str,
    lookback: int = 60,
    regime: bool = False,
    *,
    count: int = 4,
    rebalance: int = 5,
    sectors: dict | None = None,
    releases: pd.DataFrame | None = None,
) -> pd.DataFrame:
    if not 5 <= lookback <= 504 or count < 1 or rebalance < 1:
        raise ValueError("Invalid window, count or rebalance interval")
    p = panel(df)
    targets = p.close * 0
    if name in ("cash", "spy", "qqq"):
        if name != "cash":
            if name.upper() not in targets:
                raise ValueError(f"Missing benchmark {name.upper()}")
            targets.loc[:, name.upper()] = 1.0
        targets.iloc[1:, :] = np.nan
        return targets
    if name == "sma":
        active = p.close > p.close.rolling(lookback).mean()
        targets = active.div(active.sum(axis=1).clip(lower=5), axis=0)
    elif name == "passive":
        if "SPY" not in targets:
            raise ValueError("Missing SPY for passive benchmark")
        vol = p.returns.SPY.rolling(lookback).std() * np.sqrt(252)
        targets["SPY"] = (0.08 / vol).clip(0, 0.95).fillna(0)
    elif name in RANKERS:
        if name == "momentum":
            score = momentum.rank(p, lookback, sectors)
        elif name == "factor":
            score = factor_models.rank(p, lookback, releases)
        else:
            score = RANKERS[name](p, lookback)
        active = (
            score.where((p.dollars > 0) & (score > 0)).rank(axis=1, method="first", ascending=False)
            <= count
        )
        targets = active.astype(float) * min(0.95 / count, 0.20)
    else:
        raise ValueError(f"Unknown strategy {name}")
    if regime:
        targets.loc[~regimes(p, lookback).risk_on, :] = 0
    targets.iloc[np.arange(len(targets)) % rebalance != 0, :] = np.nan
    return targets
