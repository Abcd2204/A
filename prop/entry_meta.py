"""Sequential entry screening, trained only on earlier completed breakout outcomes."""
from dataclasses import dataclass
from datetime import date
from math import log

import numpy as np
from sklearn.linear_model import LogisticRegression
from sklearn.preprocessing import StandardScaler

from data.validation import calendar
from prop.breakout import prepare
from prop.regime_models import garch_sigma, squared_returns

COLUMNS = {
    "mean": (), "meta": (0, 1), "kalman": (0, 1, 2), "hmm": (0, 1, 3),
    "garch": (0, 1, 4), "all": (0, 1, 2, 3, 4),
}


def filters(window, width):
    """Forward filtering only. All filter states restart at the 29-bar window."""
    if len(window) != 29 or width < 10:
        raise ValueError("Expected a valid risk width and 29 completed bars")
    estimate = prev = window[0][0]
    variance, up = 1., .5
    levels = []
    for bar in window:
        close = bar[3]
        variance += .1
        gain = variance / (1 + variance)
        estimate += gain * (close - estimate)
        variance *= 1 - gain
        levels.append(estimate)
        prior = .95 * up + .05 * (1 - up)
        likelihood = .6 if close > prev else .4 if close < prev else .5
        up = prior * likelihood / (prior * likelihood + (1-prior) * (1-likelihood))
        prev = close
    target = max(1., float(squared_returns(window[:10]).mean()))
    return (levels[-1] - levels[-6]) / width, up, garch_sigma(window, target) / (2*width + 4)


def features(window, signal):
    """No ticket, fill, label, skipped bar or future state enters this function."""
    t = signal.trigger
    if t.relative is None or t.relative <= 0 or window[-1][3] != signal.close:
        raise ValueError("Incomplete decision inputs")
    return (log(t.relative), (signal.close - signal.prior_high) / t.width,
            *filters(window, t.width))


@dataclass(frozen=True)
class Forecast:
    probability: float
    expected_r: float
    votes: int

    @property
    def accept(self):
        return self.expected_r > 0 and self.votes >= 4


@dataclass(frozen=True)
class Observation:
    day: date
    x: tuple
    outcome: float


def fit_predict(x, y, current):
    """One training prefix or a subset of that prefix. No shuffled splits."""
    wins = y > 0
    if wins.all() or not wins.any():
        return None
    scaler = StandardScaler().fit(x)
    z = np.clip(scaler.transform(x), -3., 3.)
    test = np.clip(scaler.transform([current]), -3., 3.)
    gain, loss = float(y[wins].mean()), float(y[~wins].mean())
    values = {}
    for key, cols in COLUMNS.items():
        if cols:
            model = LogisticRegression(C=.1, solver="lbfgs", max_iter=500, tol=1e-8)
            model.fit(z[:, cols], wins)
            if model.n_iter_[0] == model.max_iter:
                raise ArithmeticError("Unconverged classifier")
            p = float(model.predict_proba(test[:, cols])[0, 1])
        else:
            p = float(wins.mean())
        values[key] = p, p * gain + (1-p) * loss
    return values


def forecast(history, current):
    n = len(history)
    if n < 30:
        return {}
    y = np.array([item.outcome for item in history])
    wins = int((y > 0).sum())
    if min(wins, n - wins) < 5:
        return {}
    x = np.array([item.x for item in history])
    full = fit_predict(x, y, current)
    votes = dict.fromkeys(COLUMNS, 0)
    for block in np.array_split(np.arange(n), 5):
        keep = np.ones(n, dtype=bool)
        keep[block] = False
        partial = fit_predict(x[keep], y[keep], current)
        if partial is not None:
            for key, (_, value) in partial.items():
                votes[key] += int(value > 0)
    return {k: Forecast(p, r, votes[k]) for k, (p, r) in full.items()}


@dataclass(frozen=True)
class Decision:
    history_n: int
    last_train: date | None
    strong_close: bool
    scores: dict


def walk(data):
    """Only intraday outcomes from at least two sessions earlier can train a decision."""
    book = prepare(data)
    index = calendar().sessions
    history, decisions = [], {}
    previous = pending = None
    for day, bars in data.items():
        pos = index.get_loc(str(day))
        if previous != pos - 1:
            history.clear()
            pending = None
        item = book[day][5]
        s = item.evidence
        scores, strong, observation = {}, False, None
        if s is not None and s.trigger.relative is not None:
            slot = s.trigger.slot
            window = bars[slot-30:slot-1]
            low = min(b[2] for b in window[-5:])
            high = max(b[1] for b in window[-5:])
            strong = high > low and (s.close - low) >= .75 * (high - low)
            x = features(window, s)
            scores = forecast(history, x)
            # Today's outcome enters the pending queue strictly after all predictions.
            net = item.reclaim.fills[1, 0][1].net
            observation = Observation(day, x, net / (2*s.trigger.width + 4))
        decisions[day] = Decision(len(history), history[-1].day if history else None,
                                  strong, scores)
        if pending is not None:
            history.append(pending)
        pending, previous = observation, pos
    return {d: b[5] for d, b in book.items()}, decisions
