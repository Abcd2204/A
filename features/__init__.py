"""Causal features. A row dated t can be used only after that session's final bar."""

from dataclasses import dataclass

import numpy as np
import pandas as pd


@dataclass(frozen=True)
class Panel:
    close: pd.DataFrame
    opening: pd.DataFrame
    dollars: pd.DataFrame
    vwap: pd.DataFrame | None
    quote_stats: dict[str, pd.DataFrame]

    @property
    def returns(self):
        return self.close.pct_change(fill_method=None)

    @property
    def market(self):
        if "SPY" in self.close:
            return self.close.SPY
        return (1 + self.returns.mean(axis=1).fillna(0)).cumprod()


def panel(df: pd.DataFrame) -> Panel:
    """Forward chain splits and cash distributions from unadjusted OHLCV."""
    if df.empty:
        raise ValueError("No price history")

    def wide(key, default=None):
        if key not in df and default is not None:
            return pd.DataFrame(default, index=price.index, columns=price.columns)
        data = df.pivot(index="date", columns="symbol", values=key).astype(float)
        if not np.isfinite(data).all().all():
            raise ValueError(f"Incomplete panel: {key}")
        return data.sort_index()

    price = wide("close")
    opening, volume = wide("open"), wide("volume")
    splits, div = wide("split", 1.0), wide("dividend", 0.0)
    if (price <= 0).any().any() or (opening <= 0).any().any() or (volume < 0).any().any():
        raise ValueError("Invalid prices or volume")
    if (splits <= 0).any().any() or (div < 0).any().any():
        raise ValueError("Invalid corporate action")
    gross = splits * (price + div) / price.shift(1)
    gross.iloc[0] = 1
    close = gross.cumprod() * price.iloc[0]
    # Separate open-to-open index with ex-date cash reinvested at the open.
    # Ex-open buyers pay the ex price and earn only subsequent distributions.
    gross_open = splits * (opening + div) / opening.shift()
    gross_open.iloc[0] = 1
    vwap = None
    if "vwap" in df:
        vwap = wide("vwap") * (close / price)
        if (vwap <= 0).any().any():
            raise ValueError("Invalid VWAP")
    stats = {name: wide(name) for name in ("spread", "imbalance") if name in df}
    if ("spread" in stats and (stats["spread"] < 0).any().any()) or (
        "imbalance" in stats and (stats["imbalance"].abs() > 1).any().any()
    ):
        raise ValueError("Invalid quote statistics")
    return Panel(close, gross_open.cumprod() * opening.iloc[0], volume * price, vwap, stats)


def regimes(p: Panel, window: int = 60) -> pd.DataFrame:
    market = p.market
    trend = market / market.rolling(window).mean() - 1
    vol = market.pct_change().rolling(20).std() * np.sqrt(252)
    breadth = (p.close > p.close.rolling(window).mean()).mean(axis=1)
    liquidity = p.dollars.median(axis=1)
    stress = liquidity < 0.5 * liquidity.rolling(window).median()
    return pd.DataFrame(
        {
            "trend": trend,
            "bull": trend > 0,
            "bear": trend < 0,
            "range": trend.abs() < 0.02,
            "high_vol": vol > 0.25,
            "vol": vol,
            "breadth": breadth,
            "liquidity_stress": stress,
            "risk_on": (trend > 0) & (vol <= 0.25) & ~stress & (breadth >= 0.4),
        }
    )


def features(p: Panel) -> dict[str, pd.DataFrame]:
    r, price, market = p.returns, p.close, p.market.pct_change()
    momentum = price.pct_change(20)
    vol = r.rolling(20).std()
    avg = price.rolling(20).mean()
    corr = r.rolling(40).corr(market)
    beta = r.rolling(40).cov(market).div(market.rolling(40).var(), axis=0)
    result = {
        "return": r,
        "momentum": momentum,
        "volatility": vol,
        "strength": momentum.rank(axis=1, pct=True),
        "liquidity": np.log1p(p.dollars.rolling(20).mean()),
        "volume_change": p.dollars / p.dollars.rolling(20).mean() - 1,
        "z": (price - avg) / price.rolling(20).std(),
        "trend": price / avg - 1,
        "beta": beta,
        "correlation": corr,
        "market_trend": price.mul(0).add(regimes(p, 40).trend, axis=0),
    }
    if p.vwap is not None:
        result["vwap_deviation"] = price / p.vwap - 1
    return result | p.quote_stats


def join_fundamentals(decisions: pd.DataFrame, releases: pd.DataFrame) -> pd.DataFrame:
    """Join by public availability, never fiscal period end. Keep revisions as new rows."""
    for frame, key in ((decisions, "decision_at"), (releases, "available_at")):
        if not isinstance(frame[key].dtype, pd.DatetimeTZDtype):
            raise ValueError("Timezone-aware timestamps required")
        if frame.duplicated(["symbol", key]).any():
            raise ValueError("Ambiguous timestamp")
    return pd.merge_asof(
        decisions.sort_values("decision_at"),
        releases.sort_values("available_at"),
        left_on="decision_at",
        right_on="available_at",
        by="symbol",
        direction="backward",
        allow_exact_matches=False,
    )


def order_flow(quotes: pd.DataFrame, trades: pd.DataFrame, seconds: int = 30) -> pd.DataFrame:
    """Diagnostics for one symbol and session. Midpoint sign is only an estimate."""
    for frame in (quotes, trades):
        if not isinstance(frame["timestamp"].dtype, pd.DatetimeTZDtype):
            raise ValueError("Timezone-aware ticks required")
    if pd.concat([quotes.symbol, trades.symbol]).nunique() != 1 or seconds < 1:
        raise ValueError("Supply one instrument")
    dates = pd.concat(
        [q.timestamp.dt.tz_convert("America/New_York").dt.date for q in (quotes, trades)]
    )
    if dates.nunique() != 1:
        raise ValueError("Supply a single session")
    q = quotes.sort_values("timestamp").copy()
    t = trades.sort_values("timestamp").copy()
    if q.timestamp.duplicated().any():
        raise ValueError("Resolve quote sequence first")
    if (
        not np.isfinite(q[["bid", "ask", "bid_size", "ask_size"]]).all().all()
        or ((q.ask <= q.bid) | (q.bid <= 0) | (q.bid_size <= 0) | (q.ask_size <= 0)).any()
    ):
        raise ValueError("Invalid quotes")
    if not np.isfinite(t[["size", "price"]]).all().all() or (t[["size", "price"]] <= 0).any().any():
        raise ValueError("Invalid trades")
    size = q.bid_size + q.ask_size
    q["imbalance"] = (q.bid_size - q.ask_size) / size
    q["microprice"] = (q.bid * q.ask_size + q.ask * q.bid_size) / size
    q["spread"] = q.ask - q.bid
    q["mid"] = (q.ask + q.bid) / 2
    out = pd.merge_asof(
        t,
        q.drop(columns="symbol"),
        on="timestamp",
        tolerance=pd.Timedelta("1s"),
        allow_exact_matches=False,
    ).set_index("timestamp")
    out["signed_volume"] = np.sign(out.price - out.mid) * out["size"]
    window = f"{seconds}s"
    out["flow"] = out.signed_volume.rolling(window).sum()
    out["intensity"] = out.price.rolling(window).count() / seconds
    out["realized_vol"] = np.sqrt(np.log(out.price).diff().pow(2).rolling(window).sum())
    return out


def latent_regimes(p: Panel, train_end) -> pd.DataFrame:
    """Fixed-training diagnostics. Return forward-filtered OOS states only."""
    from sklearn.cluster import KMeans
    from sklearn.preprocessing import StandardScaler
    from statsmodels.tsa.regime_switching.markov_regression import MarkovRegression
    from threadpoolctl import threadpool_limits

    frame = regimes(p, 40)[["vol", "trend", "breadth"]].dropna()
    train = frame.loc[:train_end]
    test = frame.loc[frame.index > pd.Timestamp(train_end)]
    if len(train) < 120 or test.empty or train.vol.std() <= 1e-7:
        raise ValueError("Require varied training data and unseen test sessions")
    with threadpool_limits(limits=1):
        scaler = StandardScaler().fit(train)
        clusters = KMeans(n_clusters=3, n_init=10, random_state=42).fit(scaler.transform(train))
        labels = clusters.predict(scaler.transform(test))
        market = p.market.pct_change().loc[frame.index].to_numpy() * 100

        def hidden(y):
            return MarkovRegression(y, k_regimes=2, trend="n", switching_variance=True)

        fit = hidden(market[: len(train)]).fit(maxiter=200, disp=False)
        var = fit.params[-2:]
        if (
            not fit.mle_retvals["converged"]
            or not np.isfinite(var).all()
            or var.max() < 1.05 * var.min()
        ):
            raise ValueError("Unidentified volatility regimes")
        output = hidden(market).filter(fit.params)
        prob = output.filtered_marginal_probabilities[len(train) :, np.argmax(var)]
    return pd.DataFrame({"cluster": labels, "high_vol_probability": prob}, index=test.index)
