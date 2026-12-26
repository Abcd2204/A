"""Causal intraday setup features and monthly models. Research only."""
from dataclasses import dataclass
from math import floor, sqrt

import numpy as np
from sklearn.linear_model import Ridge
from sklearn.preprocessing import StandardScaler

from prop.micro_proxy import POINT, TICK
from prop.regime_risk import block_indices

SLOTS = tuple(range(30, 331, 60))
HORIZON = 30
MIN_HISTORY = 60
DECAY = 0.98
SHOCK = 0.08
RIDGE = 10.0


@dataclass(frozen=True)
class Signal:
    slot: int
    state: int
    family: str
    width: float
    features: tuple
    price: float


def direction(bars):
    span = max(x[1] for x in bars) - min(x[2] for x in bars)
    return span, (bars[-1][3] - bars[0][0]) / span if span else 0.0


def state(move):
    return 2 if move >= 0.35 else 0 if move <= -0.35 else 1


def signal(prefix, slot):
    """Only data known at hh:59. The bar labelled hh:00 is never a feature."""
    if slot not in SLOTS or len(prefix) != slot - 1:
        raise ValueError("Unexpected decision boundary")
    bars = prefix[-29:]
    span, efficiency = direction(bars)
    price = bars[-1][3]
    early = bars[:14]
    family = "cash"
    if span > 0 and state(efficiency) == 2 and price > max(x[1] for x in early):
        family = "trend"
    elif (span > 0 and early[-1][3] < early[0][0]
          and price > early[-1][3] and price >= min(x[2] for x in bars) + 0.5 * span):
        family = "reversal"
    width = max(10.0, floor(0.5 * span / TICK) * TICK)
    x = (efficiency, 10000 * span / price, 10000 * (price / early[-1][3] - 1),
         10000 * (price / prefix[0][0] - 1), slot / 60, float(family == "reversal"))
    return Signal(slot, state(efficiency), family, width, x, price)


def slots(bars):
    return [i for i in SLOTS if i + HORIZON + 1 < len(bars)]


def transitions(sessions):
    # Pair each observed direction with the actual next 30 minutes at base entry.
    counts = np.ones((3, 3))
    for bars in sessions:
        for i in slots(bars):
            start = signal(bars[:i-1], i).state
            _, move = direction(bars[i:i+HORIZON])
            counts[start, state(move)] += 1
    return counts / counts.sum(axis=1, keepdims=True)


def squared_returns(bars):
    # Start each day at its first opening print, excluding overnight jumps.
    prices = np.array([bars[0][0]] + [x[3] for x in bars])
    return (10000 * np.diff(np.log(prices))) ** 2


def garch_sigma(prefix, variance):
    """Variance-targeted GARCH(1,1) forecast in dollars for one micro, 30 minutes."""
    if variance <= 0 or not np.isfinite(variance):
        raise ValueError("Invalid variance")
    v = variance
    for r2 in squared_returns(prefix):
        v = (1 - DECAY) * variance + SHOCK * r2 + (DECAY - SHOCK) * v
    # v is the forecast for the skipped minute. Integrate minutes 2 through 31.
    total = HORIZON * variance + (v - variance) * DECAY * (1 - DECAY**HORIZON) / (1 - DECAY)
    return sqrt(total) * prefix[-1][3] * POINT / 10000


@dataclass(frozen=True)
class Models:
    scaler: StandardScaler
    ridge: Ridge
    coefficients: np.ndarray
    markov: np.ndarray
    variance: float
    observations: int

    def score(self, s):
        z = self.scaler.transform([s.features])
        mean = float(self.ridge.predict(z)[0])
        estimates = self.coefficients @ np.r_[1.0, z[0]]
        return mean, float(np.quantile(estimates, 0.10))


def ridge_draws(z, y, group, days):
    """One thousand day-block refits. Keep all opportunities from a day together."""
    x = np.column_stack((np.ones(len(z)), z))
    p = x.shape[1]
    a = np.zeros((len(days), p, p))
    b = np.zeros((len(days), p))
    np.add.at(a, group, x[:, :, None] * x[:, None, :])
    np.add.at(b, group, x * y[:, None])
    paths = block_indices(days, len(days), 5, 1_000, 42)
    weights = np.zeros((len(paths), len(days)))
    np.add.at(weights, (np.arange(len(paths))[:, None], paths), 1)
    gram = (weights @ a.reshape(len(days), -1)).reshape(-1, p, p)
    gram += np.diag([0.0] + [RIDGE] * (p - 1))
    if (gram[:, 0, 0] < 1).any():
        raise ValueError("Bootstrap draw without training examples")
    return np.linalg.solve(gram, (weights @ b)[..., None])[..., 0]


def fit_models(history, labels, days):
    """Fit only on completed prior days. Labels are counterfactual trade outcomes."""
    if len(days) < MIN_HISTORY:
        raise ValueError("Insufficient training history")
    rows = [(i, s.features, net) for i, d in enumerate(days) for s, net in labels[d]]
    if len(rows) < 60:
        raise ValueError("Insufficient setups")
    group, features, target = zip(*rows)
    scaler = StandardScaler().fit(features)
    z = scaler.transform(features)
    y = np.array(target)
    ridge = Ridge(alpha=RIDGE).fit(z, y)
    return Models(
        scaler, ridge, ridge_draws(z, y, np.array(group), days),
        transitions(history[d] for d in days),
        float(np.concatenate([squared_returns(history[d]) for d in days]).mean()),
        len(rows),
    )
