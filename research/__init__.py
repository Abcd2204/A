"""QuantFlow offline research. No broker imports or deployment actions."""

import datetime as dt
import json
from pathlib import Path
from typing import Literal

from pydantic import BaseModel, ConfigDict, Field, model_validator

UNIVERSE = "SPY QQQ IWM DIA AAPL MSFT NVDA AMZN GOOGL META XLF XLK XLE XLV TLT GLD".split()
CAPITALS = range(10000, 50001, 10000)
TARGETS = [1000, 3000, 5000]
DEFAULTS = json.loads(Path("config/default.json").read_text())
FX = 7.8
CONVERSION = 0.9975
VERDICT = "NO VALIDATED EDGE"


class Run(BaseModel):
    model_config = ConfigDict(extra="forbid", allow_inf_nan=False, frozen=True)
    strategy: Literal[
        "cash", "spy", "qqq", "sma", "passive", "momentum", "reversion", "rotation", "factor"
    ]
    symbols: list[str] = Field(min_length=1, max_length=16)
    start: dt.date
    end: dt.date
    capital: int = Field(strict=True)
    cost_bps: float = Field(ge=0, le=100, strict=True)
    lookback: int = Field(ge=5, le=252, strict=True)
    latency: int = Field(ge=1, le=5, strict=True)
    regime: bool = Field(strict=True)

    @model_validator(mode="after")
    def check(self):
        if (
            self.capital not in CAPITALS
            or len(set(self.symbols)) != len(self.symbols)
            or set(self.symbols) - set(UNIVERSE)
        ):
            raise ValueError("Select approved capital and unique research symbols")
        if (
            not dt.date(2010, 1, 1) <= self.start < self.end <= dt.date(2025, 12, 31)
            or (self.end - self.start).days < 30
        ):
            raise ValueError("Use at least 30 calendar days within 2010–2025")
        if self.strategy == "qqq" and "QQQ" not in self.symbols:
            raise ValueError("Include QQQ for this benchmark")
        return self

    def variant(self, **kwargs):
        return Run(**(self.model_dump() | kwargs))

    @property
    def usd(self):
        return self.capital / FX * CONVERSION
