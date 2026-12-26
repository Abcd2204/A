"""Day-block resampling and a pre-trade, doubled-cost stress limit for research."""
from dataclasses import dataclass

import numpy as np

from data.validation import calendar


def block_indices(days, horizon, width, draws, seed):
    """Preserve within-block order. Never bridge a data gap or the sealed year."""
    if len(days) < width or min(width, draws, horizon) <= 0:
        raise ValueError("Insufficient history for blocks")
    index = calendar().sessions
    positions = np.array([index.get_loc(str(day)) for day in days])
    if (np.diff(positions) <= 0).any():
        raise ValueError("Expected strictly increasing sessions")
    starts = np.flatnonzero(positions[width-1:] - positions[:len(days)-width+1] == width - 1)
    if not len(starts):
        raise ValueError("No contiguous session blocks")
    rng = np.random.default_rng(seed)
    offsets = rng.choice(starts, (draws, (horizon + width - 1) // width))
    return (offsets[:, :, None] + np.arange(width)).reshape(draws, -1)[:, :horizon]


@dataclass(frozen=True)
class Reserve:
    """Sorted drawdown headroom at which each simulated continuation fails."""
    limits: tuple

    def failure_rate(self, loss, stop, limit):
        # Assume the proposed trade loses the planned stop first, then replay 20 days.
        used = loss + stop
        if used >= limit:
            return 1.0
        return max(float(np.searchsorted(x, used, side="right")) / len(x) for x in self.limits)


def headroom(outcomes, samples, limit):
    """For each path, find the largest permissible drawdown at its start."""
    net, high, low, drop = np.array(
        [(s.net, s.high, s.low, s.drop) for s in outcomes], dtype=float
    ).T
    changes = net[samples]
    before = changes.cumsum(axis=1) - changes
    # Today's high may follow today's low. Use the ordered intraday drop separately.
    previous = np.maximum.accumulate(before + high[samples], axis=1)
    previous = np.maximum(0, np.column_stack((np.zeros(len(samples)), previous[:, :-1])))
    lows = before + low[samples]
    fails = ((previous - lows >= limit) | (drop[samples] >= limit)).any(axis=1)
    return np.sort(np.where(fails, 0.0, limit + lows.min(axis=1)))


def reserve(days, outcomes, limit):
    if len(days) != len(outcomes):
        raise ValueError("Missing prior sessions")
    return Reserve(tuple(
        headroom(outcomes, block_indices(days, 20, size, 10_000, 42 + size), limit)
        for size in (5, 10)
    ))
