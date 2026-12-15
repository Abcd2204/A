import numpy as np
from features import join_fundamentals


def rank(p, window, releases=None):
    """Average ranks, with low-risk tilts and positive absolute momentum filter."""
    market = p.market.pct_change()
    momentum = p.close.pct_change(window)
    beta = p.returns.rolling(window).cov(market).div(market.rolling(window).var(), axis=0)
    factors = [
        momentum,
        -p.returns.rolling(window).std(),
        p.dollars.rolling(window).mean(),
        -beta.abs(),
    ]
    if releases is not None:
        # Prior-midnight cutoff is conservative, including on early closes.
        times = momentum.stack(future_stack=True).reset_index()[["date", "symbol"]]
        times["decision_at"] = times.date.dt.tz_localize("America/New_York").dt.tz_convert("UTC")
        joined = join_fundamentals(times, releases)
        for metric in ("value", "quality"):
            data = joined.pivot(index="date", columns="symbol", values=metric).astype(float)
            if np.isinf(data).any().any():
                raise ValueError("Invalid fundamental metric")
            factors.append(data)
    score = sum(f.rank(axis=1, pct=True) for f in factors) / len(factors)
    return score.where(momentum > 0)
