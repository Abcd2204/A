from strategies.momentum import rank as momentum

ETFS = frozenset("SPY QQQ IWM DIA XLF XLK XLE XLV TLT GLD".split())


def rank(p, window):
    """Long-only ETF relative strength, penalizing drawdowns and market correlation."""
    close = p.close
    dd = 1 - close / close.rolling(window).max()
    corr = p.returns.rolling(window).corr(p.market.pct_change()).clip(0, 1)
    score = momentum(p, window) * (1 - dd) / (1 + corr)
    score.loc[:, ~score.columns.isin(ETFS)] = float("nan")
    return score.where((close > close.rolling(window).mean()) & (dd <= 0.1))
