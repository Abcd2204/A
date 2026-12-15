import numpy as np


def rank(p, window, sectors=None):
    """Relative, volatility-adjusted momentum. Optionally demean within peer groups."""
    r = p.close.pct_change(window)
    score = r / (p.returns.rolling(window).std() * np.sqrt(window)).replace(0, np.nan)
    if sectors is not None:
        if set(sectors) != set(score.columns):
            raise ValueError("Supply historical sectors for all instruments")
        score -= score.T.groupby(sectors).transform("mean").T
    return score.where(r > 0)
