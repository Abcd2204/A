"""Research diagnostics only. No pair orders or weights."""

import numpy as np
from statsmodels.tsa.stattools import adfuller, coint

from features import panel


def pairs(df, left, right, lookback=120):
    prices = np.log(panel(df).close[[left, right]].tail(lookback))
    if left == right or len(prices) < 60 or lookback < 60:
        raise ValueError("Need distinct assets and 60 or more observations")
    x, y = prices[right].to_numpy(), prices[left].to_numpy()
    if any(np.ptp(a) < 1e-10 for a in (x, y)):
        raise ValueError("Constant prices")
    beta, intercept = np.polyfit(x, y, 1)
    spread = y - intercept - beta * x
    if np.std(spread) < 1e-9:
        raise ValueError("Degenerate pair")
    phi = float(np.polyfit(spread[:-1], spread[1:], 1)[0])
    half = float(-np.log(2) / np.log(phi)) if 0 < phi < 1 else None
    cut = len(x) // 2
    b0, b1 = [np.polyfit(a, b, 1)[0] for a, b in ((x[:cut], y[:cut]), (x[cut:], y[cut:]))]
    return {
        "as_of": str(prices.index[-1]),
        "samples": len(x),
        "correlation": float(prices.diff().iloc[1:].corr().iloc[0, 1]),
        "hedge_ratio": float(beta),
        "beta_change": float(b1 - b0),
        "cointegration_p": float(coint(y, x)[1]),
        "adf_p": float(adfuller(spread)[1]),
        "half_life": half,
        "research_only": True,
    }
