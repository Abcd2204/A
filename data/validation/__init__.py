"""Validation on unadjusted daily bars with explicit corporate actions."""

from functools import lru_cache
import re

import exchange_calendars as xc
import pandas as pd
import numpy as np


def check_symbols(symbols):
    if (
        not symbols
        or isinstance(symbols, str)
        or any(
            not isinstance(x, str) or not re.fullmatch(r"[A-Z][A-Z0-9.\-]{0,9}", x) for x in symbols
        )
        or len(set(symbols)) != len(symbols)
    ):
        raise ValueError("Expected unique nonempty US symbols")


@lru_cache(maxsize=1)
def calendar():
    return xc.get_calendar("XNYS", start="1990-01-01", end="2040-12-31")


def sessions(start, end):
    a, b = pd.Timestamp(start), pd.Timestamp(end)
    if (
        pd.isna(a)
        or pd.isna(b)
        or a.tz
        or b.tz
        or a.normalize() != a
        or b.normalize() != b
        or a > b
        or a.year < 1990
        or b.year > 2040
    ):
        raise ValueError("Invalid session range")
    return calendar().sessions[calendar().sessions.slice_indexer(a, b)]


def validate(df: pd.DataFrame, start=None, end=None, symbols=None):
    fields = ["open", "high", "low", "close", "volume", "dividend", "split"]
    if (
        df.empty
        or not {"symbol", "date", *fields}.issubset(df.columns)
        or df.columns.duplicated().any()
    ):
        raise ValueError("Missing daily bar data or malformed schema")
    dates = df.date
    if (
        dates.dtype != "datetime64[ns]"
        or dates.isna().any()
        or not dates.is_monotonic_increasing
        or df.duplicated(["symbol", "date"]).any()
    ):
        raise ValueError("Invalid, unsorted or duplicate session labels")
    names = list(df.symbol.unique())
    check_symbols(names)
    if symbols is not None and set(names) != set(symbols):
        raise ValueError("Wrong universe")
    expected = sessions(
        dates.min() if start is None else start, dates.max() if end is None else end
    )
    if not dates.isin(expected).all() or len(df) != len(expected) * len(names):
        raise ValueError("Missing data or off-calendar rows")
    if (
        any(df[col].dtype.kind not in "fui" for col in fields)
        or not np.isfinite(df[fields].to_numpy(dtype=float)).all()
        or (df[["low", "split", "volume"]] <= 0).any().any()
        or (df.dividend < 0).any()
        or (df.low > np.minimum(df.open, df.close)).any()
        or (df.high < np.maximum(df.open, df.close)).any()
    ):
        raise ValueError("Invalid OHLC, volume or action")
