"""Historical providers emit unadjusted prices with economic events on ex-date."""

from pathlib import Path
from typing import Protocol

import pandas as pd

from data.storage import digest


class DailyProvider(Protocol):
    def daily(self, symbols: list[str], start: str, end: str) -> pd.DataFrame: ...


def read_csv(path):
    df = pd.read_csv(Path(path), dtype={"symbol": "string"}, keep_default_na=False)
    df["date"] = pd.to_datetime(df["date"], format="%Y-%m-%d")
    return df


class LocalCSV:
    def __init__(self, path):
        self.path = Path(path)

    def daily(self, symbols, start, end):
        df = read_csv(self.path)
        df = df[df.symbol.isin(symbols) & df.date.between(start, end)]
        df = df[["date", "symbol", "open", "high", "low", "close", "volume", "dividend", "split"]]
        df.attrs.update(
            source="csv", input_sha256=digest(self.path), feed="user-supplied, coverage unverified"
        )
        return df
