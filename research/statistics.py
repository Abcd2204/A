"""USD account statistics, HKD scenarios, and seeded dependent resampling."""

from math import sqrt
import numpy as np
import pandas as pd
from scipy.stats import norm, skew, kurtosis

from . import CAPITALS, CONVERSION, FX, TARGETS


def scenarios():
    rows = []
    for cap in CAPITALS:
        usd = cap / FX * CONVERSION
        for rate in (0.05, 0.10, 0.15, 0.20, 0.24, 0.30):
            monthly = np.expm1(np.log1p(rate) / 12)
            rows.append(
                dict(
                    hkd=cap,
                    usd=usd,
                    annual_net=rate,
                    monthly_compound=monthly,
                    month_profit_hkd=cap * CONVERSION**2 * monthly,
                    first_month_liquidation_hkd=cap * ((1 + monthly) * CONVERSION**2 - 1),
                    year_profit_after_roundtrip_hkd=cap * ((1 + rate) * CONVERSION**2 - 1),
                    required_monthly={str(t): t / (cap * CONVERSION**2) for t in TARGETS},
                )
            )
    return rows


def safe(x):
    return float(x) if x is not None and np.isfinite(x) else None


def summarize(result, benchmark, initial):
    d = result.daily.copy()
    e = d.equity.astype(float)
    r = e.pct_change().fillna(0)
    b = benchmark.daily.equity.reindex(e.index)
    if b.isna().any() or len(d) < 2:
        raise ValueError("Incompatible benchmark or insufficient sessions")
    net = e.iloc[-1] / initial - 1
    dd = d.drawdown
    worst = d.get("worst_drawdown", dd).max()
    vol = r.std() * sqrt(252)
    downside = np.sqrt(np.mean(r.clip(upper=0) ** 2) * 252)
    cagr = (1 + net) ** (252 / (len(r) - 1)) - 1
    months = e.resample("ME").last()
    mr = months / months.shift(fill_value=initial) - 1
    pnl = np.array([t["pnl"] for t in result.trades if t.get("pnl") is not None], dtype=float)
    wins, losses = pnl[pnl > 0], pnl[pnl < 0]

    def change(period):
        hits = e[e.index.to_period(period) != e.index[-1].to_period(period)]
        return e.iloc[-1] - (hits.iloc[-1] if len(hits) else initial)

    br = b.pct_change().fillna(0)
    # Diagnostic ex-post volatility normalization. Never lever up either path.
    match = min(br.std(), r.std())

    def scaled(x):
        return (1 + x * (match / x.std())).prod() - 1 if x.std() > 0 else 0

    metrics = dict(
        equity=e.iloc[-1],
        cash=d.cash.iloc[-1],
        exposure=d.exposure.iloc[-1],
        drawdown=dd.iloc[-1],
        daily=change("D"),
        weekly=change("W-SUN"),
        monthly=change("M"),
        total_return=net,
        gross_return=d.gross_equity.iloc[-1] / initial - 1,
        hkd_return_after_fx=(1 + net) * CONVERSION**2 - 1,
        cagr=cagr,
        volatility=vol,
        sharpe=r.mean() * 252 / vol if vol else None,
        sortino=r.mean() * 252 / downside if downside else None,
        calmar=cagr / worst if worst else None,
        max_drawdown=worst,
        profit_factor=wins.sum() / -losses.sum() if len(losses) else None,
        win_rate=(pnl > 0).mean() if len(pnl) else None,
        avg_win=wins.mean() if len(wins) else None,
        avg_loss=losses.mean() if len(losses) else None,
        expectancy=pnl.mean() if len(pnl) else None,
        closed_fills=len(pnl),
        turnover=d.turnover.sum(),
        costs=d.cost.sum(),
        avg_exposure=d.exposure.mean(),
        benchmark_return=b.iloc[-1] / initial - 1,
        matched_excess=scaled(r) - scaled(br),
        losing_month=(mr < 0).mean(),
    )
    d["benchmark"] = b
    d["rolling_sharpe"] = r.rolling(63).mean() * sqrt(252) / r.rolling(63).std().replace(0, np.nan)
    d["drawdown"] = dd
    d["date"] = e.index.strftime("%Y-%m-%d")
    return (
        {k: safe(v) for k, v in metrics.items()},
        d,
        [{"month": str(i)[:7], "return": float(x)} for i, x in mr.items()],
    )


def returns(report):
    x = pd.DataFrame(report["daily"]).set_index("date").equity
    x.index = pd.to_datetime(x.index)
    return x.pct_change().dropna()


def bootstrap(r, trials, block=10, paths=1000, seed=42):
    """Moving blocks, empirical percentile intervals and centered mean test."""
    x = np.asarray(r, float)
    if (
        len(x) < max(63, 2 * block)
        or not np.isfinite(x).all()
        or np.any(x <= -1)
        or trials < 1
        or block < 1
    ):
        raise ValueError("Need finite net daily returns and sufficient observations")
    rng = np.random.default_rng(seed)

    def sample(n):
        starts = rng.integers(0, len(x) - block + 1, size=(paths, (n + block - 1) // block))
        return x[(starts[:, :, None] + np.arange(block)).reshape(paths, -1)[:, :n]]

    avg = sample(len(x)).mean(axis=1)
    p = (1 + int((avg - x.mean() >= x.mean()).sum())) / (paths + 1)
    paths_usd = np.cumprod(1 + sample(252), axis=1)
    month = (paths_usd[:, 20] - 1) * CONVERSION**2
    year = paths_usd[:, -1] * CONVERSION**2 - 1
    high = np.maximum(1, np.maximum.accumulate(paths_usd, axis=1))
    psr = None
    if x.std() > 0:
        s = x.mean() / x.std(ddof=1)
        variance = 1 - skew(x) * s + (kurtosis(x, fisher=False) - 1) * s * s / 4
        if variance > 0:
            psr = safe(norm.cdf(s * sqrt(len(x) - 1) / sqrt(variance)))
    return dict(
        paths=paths,
        seed=seed,
        block=block,
        sessions=len(x),
        annualized_mean_ci95=(np.quantile(avg, [0.025, 0.975]) * 252).tolist(),
        one_sided_p=p,
        bonferroni_p=min(1, p * trials),
        psr_vs_zero_iid=psr,
        annual_hkd_return_p05_p50_p95=np.quantile(year, [0.05, 0.5, 0.95]).tolist(),
        p_drawdown_over_10=float(((1 - paths_usd / high).max(axis=1) > 0.1).mean()),
        p_losing_month=float((month < 0).mean()),
        p_losing_first_month_liquidated=float((paths_usd[:, 20] * CONVERSION**2 < 1).mean()),
        p_monthly_target={
            str(c): {str(t): float((month * c >= t).mean()) for t in TARGETS} for c in CAPITALS
        },
    )


def selection_risk(sleeves):
    """CSCV diagnostic on fixed, precomputed development returns. Never used to train."""
    from itertools import combinations

    x = sleeves.loc[:, sleeves.std() > 1e-10]
    if len(x) < 240 or len(x.columns) < 3:
        return {"status": "insufficient nonconstant variants or sessions"}
    sharpes = x.mean() / x.std()
    n = len(x.columns)
    champion = sharpes.idxmax()
    euler = np.euler_gamma
    threshold = sharpes.std() * (
        (1 - euler) * norm.ppf(1 - 1 / n) + euler * norm.ppf(1 - 1 / (n * np.e))
    )
    s = sharpes[champion]
    variance = 1 - skew(x[champion]) * s + (kurtosis(x[champion], fisher=False) - 1) * s * s / 4
    dsr = (
        safe(norm.cdf((s - threshold) * sqrt(len(x) - 1) / np.sqrt(variance)))
        if variance > 0
        else None
    )
    blocks = np.array_split(np.arange(len(x)), 8)
    percentiles = []
    for subset in combinations(range(8), 4):
        mask = np.zeros(len(x), dtype=bool)
        mask[np.concatenate([blocks[i] for i in subset])] = True
        a, b = x[mask], x[~mask]
        if min(a.std().min(), b.std().min()) < 1e-10:
            continue
        best = (a.mean() / a.std()).idxmax()
        rank = (b.mean() / b.std()).rank()[best] / (n + 1)
        percentiles.append(rank)
    return dict(
        variants=n,
        descriptive_leader=champion,
        deflated_sharpe_probability=dsr,
        valid_partitions=len(percentiles),
        pbo=float(np.mean(np.asarray(percentiles) <= 0.5)) if len(percentiles) == 70 else None,
    )
