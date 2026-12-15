"""Read-only Alpaca v2 IEX bars and v1 corporate actions. No order endpoint."""

from pathlib import Path
import os
import time

import httpx
import pandas as pd

from data.providers import read_csv
from data.storage import load_daily, save_daily, digest
from data.validation import check_symbols, sessions, utc, validate

NY = "America/New_York"
INTERVALS = ("1Min", "5Min", "15Min", "1Hour", "1Day")


def credentials():
    key = os.getenv("ALPACA_PAPER_KEY")
    secret = os.getenv("ALPACA_PAPER_SECRET")
    if not (key and secret):
        raise RuntimeError("Paper market data keys missing")
    return key, secret


class History:
    def __init__(self, cache, actions=None, client=None):
        self.root = Path(cache)
        self.actions = actions
        self.get = client or httpx.get
        self.next_allowed = 0.0

    def pages(self, route, params):
        if route not in {
            "v2/stocks/bars",
            "v2/stocks/quotes",
            "v2/stocks/trades",
            "v1/corporate-actions",
        }:
            raise ValueError("Unexpected data route")
        key, secret = credentials()
        seen = set()
        for _ in range(1000):
            for attempt in range(4):
                time.sleep(max(0.0, self.next_allowed - time.monotonic()))
                self.next_allowed = time.monotonic() + 0.4
                try:
                    resp = self.get(
                        "https://data.alpaca.markets/" + route,
                        headers={"APCA-API-KEY-ID": key, "APCA-API-SECRET-KEY": secret},
                        params=params,
                        timeout=30.0,
                        follow_redirects=False,
                    )
                except httpx.TransportError:
                    if attempt == 3:
                        raise RuntimeError("Market data unavailable") from None
                    time.sleep(2**attempt)
                    continue
                if resp.status_code == 200:
                    break
                if resp.status_code not in {429, 500, 502, 503, 504} or attempt == 3:
                    raise RuntimeError(f"Market data HTTP {resp.status_code}")
                retry = resp.headers.get("Retry-After", "0")
                if not retry.isdigit():
                    raise RuntimeError("Rate limited, retry later")
                wait = max(
                    int(retry),
                    float(resp.headers.get("X-RateLimit-Reset", 0)) - time.time(),
                    60 if resp.status_code == 429 else 2**attempt,
                )
                if wait > 120:
                    raise RuntimeError("Rate limited, retry later")
                time.sleep(wait)
            page = resp.json()
            # All four OpenAPI schemas require an explicit token (null at EOF).
            # A truncated response cannot establish a complete action ledger.
            if not isinstance(page, dict) or "next_page_token" not in page:
                raise ValueError("Missing pagination metadata")
            token = page["next_page_token"]
            if token is not None and (not isinstance(token, str) or not token or token in seen):
                raise ValueError("Invalid or repeated pagination token")
            if page.get("currency", "USD") != "USD":
                raise ValueError("Non-USD market data")
            yield page
            if token is None:
                return
            seen.add(token)
            params = dict(params, page_token=token)
        raise ValueError("Page limit exceeded, request a shorter interval")

    def records(self, symbols, start, end, kind="bars", interval="1Day"):
        """Stream pages as UTC records. Request [start, end) with explicit offsets."""
        check_symbols(symbols)
        start, end = utc(start), utc(end)
        if start >= end or kind not in {"bars", "quotes", "trades"} or interval not in INTERVALS:
            raise ValueError("Invalid historical query")
        params = dict(
            symbols=",".join(symbols),
            feed="iex",
            limit=10000,
            sort="asc",
            start=start.isoformat(),
            end=(end - pd.Timedelta(nanoseconds=1)).isoformat(),
            asof="-",
        )
        if kind == "bars":
            params.update(timeframe=interval, adjustment="raw")
        for page in self.pages(f"v2/stocks/{kind}", params):
            for symbol, rows in (page[kind] or {}).items():
                if symbol not in symbols:
                    raise ValueError("Unexpected symbol")
                for row in rows:
                    ts = utc(row["t"])
                    if not start <= ts < end:
                        raise ValueError("Record out of bounds")
                    if kind == "bars":
                        yield dict(
                            timestamp=ts,
                            symbol=symbol,
                            open=row["o"],
                            high=row["h"],
                            low=row["l"],
                            close=row["c"],
                            volume=row["v"],
                            vwap=row.get("vw"),
                            feed="historical-iex",
                        )
                    else:
                        from .stream import tick

                        yield tick(dict(row, S=symbol, T=kind[0]), "historical-iex")

    def corporate(self, symbols, start, end):
        # API filters by process date, which may differ materially from ex-date.
        params = dict(
            symbols=",".join(symbols),
            limit=1000,
            data_quality="all",
            start=str((start - pd.Timedelta(days=120)).date()),
            end=str((end + pd.Timedelta(days=120)).date()),
        )
        rows = []
        seen = set()
        for page in self.pages("v1/corporate-actions", params):
            for category, events in page["corporate_actions"].items():
                for event in events:
                    # Process dates can overlap an adjacent backtest. An event
                    # with an explicit ex-date beyond this window cannot veto it.
                    date = pd.Timestamp(event.get("ex_date"))
                    if pd.isna(date):
                        raise ValueError("Unknown ex-date, review actions manually")
                    if not start <= date <= end:
                        continue
                    if category not in {"cash_dividends", "forward_splits", "reverse_splits"}:
                        raise ValueError("Unsupported action, supply independently reviewed CSV")
                    if event["id"] in seen or event.get("currency", "USD") != "USD":
                        raise ValueError("Duplicate or non-USD corporate action")
                    seen.add(event["id"])
                    if event["symbol"] not in symbols:
                        raise ValueError("Incorrect symbol")
                    row = dict(date=date, symbol=event["symbol"], dividend=0.0, split=1.0)
                    if category == "cash_dividends":
                        row["dividend"] = event["rate"]
                    else:
                        if min(event["new_rate"], event["old_rate"]) <= 0:
                            raise ValueError("Invalid split ratio")
                        row["split"] = event["new_rate"] / event["old_rate"]
                    rows.append(row)
        return pd.DataFrame(rows, columns=["date", "symbol", "dividend", "split"])

    def daily(self, symbols, start, end):
        check_symbols(symbols)
        dates = sessions(start, end)
        if not len(dates) or dates[-1] >= pd.Timestamp.now(tz=NY).tz_localize(None).normalize():
            raise ValueError("Use past sessions only")
        blocks = []
        for symbol in sorted(symbols):
            for group in dates.to_period("M").unique():
                days = dates[dates.to_period("M") == group]
                cache = (
                    self.root / "iex-v1" / symbol / f"{days[0]:%Y%m%d}-{days[-1]:%Y%m%d}.parquet"
                )
                if cache.exists():
                    block = load_daily(cache, raw_cache=True)
                    validate(block, days[0], days[-1], [symbol])
                    if block.attrs["source"] != "alpaca-iex":
                        raise ValueError("Wrong cache provider")
                else:
                    block = pd.DataFrame(
                        self.records(
                            [symbol],
                            days[0].tz_localize(NY),
                            (days[-1] + pd.Timedelta(days=1)).tz_localize(NY),
                        )
                    )
                    if block.empty:
                        raise ValueError("No IEX bars")
                    block["date"] = block.pop("timestamp").dt.tz_convert(NY).dt.tz_localize(None)
                    block = block.drop(columns=["vwap", "feed"]).drop_duplicates()
                    block = block.assign(dividend=0.0, split=1.0)
                    block.attrs.update(
                        source="alpaca-iex",
                        stage="raw-before-actions",
                        fetched=pd.Timestamp.now(tz="UTC").isoformat(),
                    )
                    validate(block, days[0], days[-1], [symbol])
                    save_daily(block, cache)
                blocks.append(block)
        panel = pd.concat(blocks, ignore_index=True).drop(columns=["dividend", "split"])
        if self.actions:
            actions = read_csv(self.actions)
            if actions.duplicated(["date", "symbol"]).any():
                raise ValueError("Expected one action row per symbol and date")
            source = digest(self.actions)
        else:
            actions = self.corporate(symbols, dates[0], dates[-1])
            source = "alpaca-v1-process-buffer-120d"
        panel = panel.assign(dividend=0.0, split=1.0).set_index(["date", "symbol"])
        for row in actions.itertuples():
            key = row.date, row.symbol
            if key not in panel.index or row.split <= 0 or row.dividend < 0:
                raise ValueError("Invalid or off-panel action")
            panel.loc[key, "dividend"] += row.dividend
            panel.loc[key, "split"] *= row.split
        panel = panel.reset_index()
        panel.attrs = dict(
            source="alpaca-iex",
            feed="historical-iex",
            actions=source,
            bar_downloads=[b.attrs["fetched"] for b in blocks],
        )
        return panel
