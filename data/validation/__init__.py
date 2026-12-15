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


def check_prices(df):
    prices = ["open", "high", "low", "close", "volume"]
    if (
        any(df[col].dtype.kind not in "fui" for col in prices)
        or not np.isfinite(df[prices].to_numpy(dtype=float)).all()
        or (df[["low", "volume"]] <= 0).any().any()
        or (df.low > np.minimum(df.open, df.close)).any()
        or (df.high < np.maximum(df.open, df.close)).any()
    ):
        raise ValueError("Invalid OHLC or volume")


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
    check_prices(df)
    fields = ["dividend", "split"]
    if (
        any(df[col].dtype.kind not in "fui" for col in fields)
        or not np.isfinite(df[fields].to_numpy(dtype=float)).all()
        or (df.split <= 0).any()
        or (df.dividend < 0).any()
    ):
        raise ValueError("Invalid OHLC, volume or action")


def outliers(df, threshold=0.25):
    """Flag large ex-action moves for review without silently altering prices."""
    validate(df)
    previous = df.groupby("symbol").close.shift()
    jump = (df.close + df.dividend) * df.split / previous - 1
    return df.assign(change=jump).loc[jump.abs() > threshold, ["date", "symbol", "change"]]


def utc(value):
    ts = pd.Timestamp(value)
    if ts.tzinfo is None or pd.isna(ts):
        raise ValueError("Timestamp must have explicit UTC offset")
    return ts.tz_convert("UTC")


def fresh(timestamp, now, max_seconds):
    delta = (utc(now) - utc(timestamp)).total_seconds()
    return 0 <= delta <= max_seconds


def last_completed(now, lag_minutes=15):
    """Last completed exchange session plus a provider dissemination buffer."""
    if lag_minutes < 0:
        raise ValueError("Negative lag")
    cutoff = utc(now) - pd.Timedelta(minutes=lag_minutes)
    cal = calendar()
    i = cal.closes.searchsorted(cutoff, side="right")
    if not i or cutoff.year > 2040:
        raise ValueError("Calendar out of bounds")
    return cal.sessions[i - 1]


def intraday(records, symbols, start, end, minutes=1):
    """Audit full regular sessions. Missing bars may reflect IEX inactivity or halts.

    Supply only regular-session bars aligned to the open. Aggregations starting
    before the open or crossing the close are unsuitable for this audit.
    """
    check_symbols(symbols)
    if minutes not in {1, 5, 15}:
        raise ValueError("Use 1, 5 or 15 minute regular-session bars")
    days = sessions(start, end)
    if len(days) > 31 or not len(days):
        raise ValueError("Audit 1–31 sessions per batch")
    cal = calendar()
    expected = pd.MultiIndex.from_product(
        [
            symbols,
            pd.DatetimeIndex(
                [
                    t
                    for d in days
                    for t in pd.date_range(
                        cal.session_open(d),
                        cal.session_close(d),
                        freq=f"{minutes}min",
                        inclusive="left",
                    )
                ]
            ),
        ],
        names=["symbol", "timestamp"],
    )
    frame = pd.DataFrame(records).drop_duplicates()
    check_prices(frame)
    frame["timestamp"] = frame.timestamp.map(utc)
    frame = frame.set_index(["symbol", "timestamp"]).sort_index()
    if frame.index.has_duplicates or len(frame.index.difference(expected)):
        raise ValueError("Conflicting or off-calendar intraday bars")
    return frame, expected.difference(frame.index)
