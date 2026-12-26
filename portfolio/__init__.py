"""Constrained sizing across sleeves. All exposures are fractions of account equity."""

from dataclasses import dataclass

import numpy as np
import pandas as pd
from scipy.optimize import minimize
from sklearn.covariance import LedoitWolf


@dataclass(frozen=True)
class Limits:
    position: float = 0.2
    sector: float = 0.4
    strategy: float = 0.3
    turnover: float = 0.5
    reserve: float = 0.1
    buying_power: float = 1.0
    volatility: float = 0.1

    def __post_init__(self):
        if not all(0 <= value <= 1 for value in vars(self).values()):
            raise ValueError("Limits must be fractions between zero and one")


def _target(method, cov, expected, previous, limits):
    n = len(cov)
    inverse = 1 / np.sqrt(cov.diagonal())
    equal = np.full(n, 1 / n)
    if method == "equal":
        return equal
    if method == "inverse_volatility":
        return inverse / inverse.sum()
    if method == "volatility_target":
        scale = limits.volatility / np.sqrt(equal @ cov @ equal)
        return equal * min(scale, 1.0)
    if method == "risk_parity":
        # Full covariance shrinkage can put the starting point exactly at the optimum.
        # For diagonal covariance, equal risk contributions imply w_i ∝ 1 / sigma_i.
        if np.array_equal(cov, np.diag(cov.diagonal())):
            return inverse / inverse.sum()

        def objective(x):
            marginal = cov @ x
            loss = x @ marginal / 2 - np.log(x).mean()
            return loss, marginal - 1 / (n * x)

        result = minimize(
            objective,
            inverse / np.sqrt(n),
            jac=True,
            bounds=[(1e-8, None)] * n,
            method="L-BFGS-B",
            tol=1e-11,
        )
    elif method == "mean_variance":
        # Annual forecasts are clipped and shrunk toward zero for stability.
        mu = 0.5 * np.clip(expected, -0.25, 0.25)

        def utility(x):
            return 3 * x @ cov @ x - x @ mu + 0.01 * np.square(x - previous).sum()

        result = minimize(
            utility,
            equal,
            bounds=[(0, 1)] * n,
            constraints={"type": "ineq", "fun": lambda x: 1 - x.sum()},
            method="SLSQP",
            tol=1e-11,
        )
    elif method == "correlation":
        correlation = cov * np.outer(inverse, inverse)
        score = inverse / np.maximum(1, correlation.clip(min=0).sum(axis=1))
        return score / score.sum()
    else:
        raise ValueError("Unknown allocation method")
    if not result.success:
        raise ValueError("Failed to estimate target")
    return result.x / result.x.sum() if method == "risk_parity" else result.x


def allocate(
    returns: pd.DataFrame,
    method: str = "equal",
    *,
    holdings: pd.DataFrame | None = None,
    sectors: dict | None = None,
    current: pd.Series | None = None,
    actual: pd.Series | None = None,
    expected: pd.Series | None = None,
    limits: Limits = Limits(),
) -> pd.Series:
    """Pass a trailing return sample only. holdings rows are strategies, columns assets."""
    names = returns.columns
    n = len(names)
    if n == 0 or len(returns) < 20 or not names.is_unique or not np.isfinite(returns).all().all():
        raise ValueError("Need 20+ finite return observations per unique strategy")
    if not returns.index.is_monotonic_increasing or not returns.index.is_unique:
        raise ValueError("Expected unique chronological samples")
    if holdings is None:
        holdings = pd.DataFrame(np.eye(n), index=names, columns=names)
    if (
        set(holdings.index) != set(names)
        or not holdings.index.is_unique
        or not holdings.columns.is_unique
    ):
        raise ValueError("Invalid holdings dimensions")
    matrix = holdings.loc[names].to_numpy()
    if not np.isfinite(matrix).all() or matrix.min() < 0 or np.any(matrix.sum(axis=1) > 1 + 1e-10):
        raise ValueError("Invalid sleeve holdings")
    sectors = dict.fromkeys(holdings.columns, "unknown") if sectors is None else sectors
    if not set(holdings.columns).issubset(sectors) or any(
        not isinstance(sectors[c], str) or not sectors[c] for c in holdings
    ):
        raise ValueError("Missing sector")
    grouped = holdings.loc[names].T.groupby(sectors).sum().to_numpy()
    prev = np.zeros(n) if current is None else current.loc[names].to_numpy()
    mu = returns.mean().to_numpy() * 252 if expected is None else expected.loc[names].to_numpy()
    if (
        (current is not None and set(current.index) != set(names))
        or prev.shape != (n,)
        or mu.shape != (n,)
        or not np.isfinite([prev, mu]).all()
        or prev.min() < 0
        or prev.sum() > 1 + 1e-10
    ):
        raise ValueError("Invalid current weights or annual forecasts")
    if actual is not None:
        if not actual.index.is_unique or set(actual.index) != set(holdings.columns):
            raise ValueError("Supply all current asset weights including uninvested names")
        inventory = actual.loc[holdings.columns].to_numpy()
        if not np.isfinite(inventory).all() or inventory.min() < 0 or inventory.sum() > 1 + 1e-10:
            raise ValueError("Invalid current asset weights")
    else:
        inventory = prev @ matrix
    cov = LedoitWolf().fit(returns).covariance_ * 252 + np.eye(n) * 1e-9
    target = _target(method, cov, mu, prev, limits)

    def slack(z):
        w, sleeves, buy = z[:n], z[n : 2 * n], z[2 * n :]
        delta = w @ matrix - inventory
        # buy >= positive(delta), turnover = 2*buy - delta
        return np.r_[
            1 - limits.reserve - w.sum(),
            limits.position - w @ matrix,
            limits.sector - grouped @ w,
            limits.volatility**2 - w @ cov @ w,
            buy - delta,
            limits.buying_power - buy.sum(),
            limits.turnover - (2 * buy - delta).sum(),
            sleeves - (w - prev),
            limits.turnover - (2 * sleeves - (w - prev)).sum(),
            limits.buying_power - sleeves.sum(),
        ]

    result = minimize(
        lambda z: np.square(z[:n] - target).sum() + 1e-6 * z[n:].sum(),
        np.r_[np.minimum(prev, limits.strategy), np.zeros(n + len(inventory))],
        bounds=[(0, limits.strategy)] * n + [(0, 1)] * (n + len(inventory)),
        method="SLSQP",
        constraints={"type": "ineq", "fun": slack},
        options={"maxiter": 500, "ftol": 1e-11},
    )
    if not result.success or not np.isfinite(result.x).all() or slack(result.x).min() < -1e-8:
        raise ValueError("Allocation infeasible; suspend and reconcile")
    return pd.Series(result.x[:n], index=names, name=method)


METHODS = (
    "equal",
    "inverse_volatility",
    "volatility_target",
    "risk_parity",
    "mean_variance",
    "correlation",
)


def compare(returns: pd.DataFrame, **kwargs) -> pd.DataFrame:
    """Compare resource allocations for the same trailing training sample and limits."""
    return pd.concat([allocate(returns, m, **kwargs) for m in METHODS], axis=1)
