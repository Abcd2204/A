def rank(p, window):
    """Lower Bollinger-band reversal with adverse trend and participation filters."""
    avg = p.close.rolling(window).mean()
    sd = p.close.rolling(window).std()
    z = (p.close - avg) / sd
    stable = p.close >= p.close.rolling(window * 2).mean() * 0.95
    flow = True if p.vwap is None else p.close < p.vwap
    return (-z).where((z < -2) & stable & flow)
