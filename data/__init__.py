"""Daily research data use timezone-naive NY session labels, never execution times."""

import hashlib

import numpy as np
import pandas as pd

from .validation import check_symbols, sessions, validate

__all__ = ["synthetic", "validate", "sessions"]


def synthetic(symbols: list[str], start: str, end: str, seed: int = 42) -> pd.DataFrame:
    """Driftless common shocks plus independent shocks. Fixtures only."""
    check_symbols(symbols)
    dates = sessions(start, end)
    n = len(dates)
    if not n:
        raise ValueError("No sessions in requested range")
    # Each stream is stable under changes to symbol order, universe and end date.
    common = np.random.default_rng(seed).normal(0, 0.008, n)
    chunks = []
    for symbol in sorted(symbols):
        key = hashlib.sha256(f"{seed}-{symbol}".encode()).digest()
        noise = np.random.default_rng(int.from_bytes(key)).standard_normal((n, 5)).T
        close = 100 * np.exp(np.cumsum(common + 0.009 * noise[0]))
        opening = np.r_[100.0, close[:-1]] * np.exp(0.004 * noise[1])
        chunks.append(
            pd.DataFrame(
                dict(
                    symbol=symbol,
                    date=dates,
                    open=opening,
                    close=close,
                    high=np.maximum(opening, close) * np.exp(0.005 * abs(noise[2])),
                    low=np.minimum(opening, close) * np.exp(-0.005 * abs(noise[3])),
                    volume=np.rint(1e7 * np.exp(0.4 * noise[4])).astype("int64"),
                    dividend=0.0,
                    split=1.0,
                )
            )
        )
    result = pd.concat(chunks).sort_values(["date", "symbol"], ignore_index=True)
    result.attrs["source"] = "synthetic"
    result.attrs["seed"] = seed
    validate(result)
    return result
