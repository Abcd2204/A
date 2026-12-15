import asyncio
import json

import httpx
import pandas as pd
import pytest

from data.ingestion import ingest
from data.providers import LocalCSV
from data.providers.alpaca import History
from data.providers.stream import stream, tick
from data.storage import liquidity, load_daily
from data.validation import last_completed, fresh, utc


# One published IEX bar from https://docs.alpaca.markets/docs/market-data-faq
SAMPLE = {
    "t": "2023-09-29T04:00:00Z",
    "o": 172.015,
    "h": 173.06,
    "l": 170.36,
    "c": 171.29,
    "v": 923134,
    "vw": 171.716432,
}
BAR = {"bars": {"AAPL": [SAMPLE]}, "next_page_token": None}
DATE = "2023-09-29"
QUOTE = {"T": "q", "S": "AAPL", "t": SAMPLE["t"], "bp": 100.2, "ap": 100.4, "bs": 1, "as": 2}


@pytest.fixture
def authorized(monkeypatch):
    monkeypatch.setenv("ALPACA_PAPER_KEY", "test")
    monkeypatch.setenv("ALPACA_PAPER_SECRET", "test")


def test_ingest(tmp_path, authorized):
    replies = iter(
        [
            BAR,
            dict(corporate_actions={}, next_page_token=None),
            dict(corporate_actions={}, next_page_token=None),
        ]
    )

    def get(url, params, **kwargs):
        if url.endswith("/bars"):
            assert params["feed"] == "iex" and params["adjustment"] == "raw"
        return httpx.Response(200, json=next(replies))

    for _ in range(2):
        output = tmp_path / "data.parquet"
        meta = ingest(History(tmp_path, client=get), ["AAPL"], DATE, DATE, output)
        assert meta["rows"] == 1 and meta["provenance"]["source"] == "alpaca-iex"
        assert load_daily(output).date.iloc[0] == pd.Timestamp(DATE)
    assert liquidity(output).median_dollar_volume[0] == pytest.approx(923134 * 171.29)
    output.write_bytes(output.read_bytes() + b"!")
    with pytest.raises(ValueError):
        load_daily(output)


def test_csv(tmp_path):
    path = tmp_path / "raw.csv"
    output = tmp_path / "panel.parquet"
    body = (
        "date,symbol,open,high,low,close,volume,dividend,split\n"
        + f"{DATE},AAPL,10,11,9,10,1000,0,1\n" * 2
    )
    path.write_text(body)
    assert ingest(LocalCSV(path), ["AAPL"], DATE, DATE, output)["rows"] == 1
    path.write_text(body + "2023-10-02,AAPL,15,16,14,15,1000,0,1\n")
    with pytest.raises(ValueError, match="Review"):
        ingest(LocalCSV(path), ["AAPL"], DATE, "2023-10-02", output)
    assert len(load_daily(output)) == 1


def test_paging_rate_limit_and_transport(monkeypatch, authorized, tmp_path):
    items = iter(
        [
            httpx.ConnectError("test"),
            httpx.Response(429),
            httpx.Response(200, json=dict(next_page_token="p")),
            httpx.Response(200, json=dict(next_page_token=None)),
        ]
    )

    def get(url, params, **kw):
        val = next(items)
        if isinstance(val, Exception):
            raise val
        if val.status_code == 200 and val.json()["next_page_token"] is None:
            assert params["page_token"] == "p"
        return val

    waits = []
    monkeypatch.setattr("time.sleep", waits.append)
    assert len(list(History(tmp_path, client=get).pages("v2/stocks/quotes", {}))) == 2
    assert 60 in waits


def test_actions(authorized, tmp_path):
    events = {
        "cash_dividends": [dict(id="i", symbol="X", rate=0.3, ex_date=DATE)],
        "forward_splits": [dict(id="j", symbol="X", new_rate=2, old_rate=1, ex_date=DATE)],
    }
    history = History(
        tmp_path,
        client=lambda *a, **k: httpx.Response(
            200, json={"corporate_actions": events, "next_page_token": None}
        ),
    )
    actions = history.corporate(["X"], pd.Timestamp(DATE), pd.Timestamp(DATE))
    assert actions.split.prod() == 2 and actions.dividend.sum() == 0.3


def test_time():
    assert str(last_completed("2023-11-24T18:10Z").date()) == "2023-11-22"
    assert str(last_completed("2023-11-24T18:15Z").date()) == "2023-11-24"
    assert str(last_completed("2024-03-11T20:16Z").date()) == "2024-03-11"
    assert not fresh(DATE + "T19:00Z", DATE + "T19:00:10Z", 5)
    assert not fresh(DATE + "T19:01Z", DATE + "T19:00:10Z", 60)
    with pytest.raises(ValueError):
        utc(DATE)
    with pytest.raises(ValueError):
        tick(dict(QUOTE, bp=300.0), "test")


def test_reconnect(monkeypatch, authorized):
    class Fake:
        counter = 0

        async def __aenter__(self):
            Fake.counter += 1
            if Fake.counter == 1:
                raise OSError()
            self.incoming = iter(["connected", "authenticated"])
            return self

        async def __aexit__(self, *args):
            pass

        async def recv(self):
            return json.dumps([dict(T="success", msg=next(self.incoming))])

        async def send(self, data):
            pass

        async def __aiter__(self):
            yield json.dumps([QUOTE])

    async def instant(*args):
        pass

    monkeypatch.setattr(asyncio, "sleep", instant)

    async def go():
        s = stream(["AAPL"], connector=lambda *a, **k: Fake())
        assert (await anext(s))["type"] == "gap"
        assert (await anext(s))["ask"] == 100.4
        await s.aclose()

    asyncio.run(go())


def test_intraday_early_close_and_dst():
    from data.validation import intraday

    bar = dict(
        symbol="AAPL",
        timestamp="2023-11-24T14:30Z",
        open=20,
        high=21,
        low=19,
        close=20.0,
        volume=50,
    )
    bars, gaps = intraday([bar, bar], ["AAPL"], "2023-11-24", "2023-11-24", 15)
    assert len(bars) == 1 and len(gaps) == 13
    with pytest.raises(ValueError, match="off-calendar"):
        intraday([dict(bar, timestamp="2023-11-24T18:00Z")], ["AAPL"], "2023-11-24", "2023-11-24")
    _, gaps = intraday(
        [dict(bar, timestamp="2024-03-11T13:30Z")], ["AAPL"], "2024-03-11", "2024-03-11"
    )
    assert len(gaps) == 389


def test_intraday_history(authorized, tmp_path):
    history = History(
        tmp_path,
        client=lambda *a, **k: httpx.Response(
            200, json={"quotes": {"AAPL": [QUOTE]}, "next_page_token": None}
        ),
    )
    records = list(history.records(["AAPL"], DATE + "T00:00Z", DATE + "T20:00Z", "quotes"))
    assert records[0]["feed"] == "historical-iex" and records[0]["bid_size"] == 1
    with pytest.raises(ValueError, match="bounds"):
        list(history.records(["AAPL"], DATE + "T05:00Z", DATE + "T06:00Z", "quotes"))


def test_deny_no_credentials(tmp_path, monkeypatch):
    monkeypatch.delenv("ALPACA_PAPER_KEY", raising=False)
    with pytest.raises(RuntimeError, match="keys missing"):
        History(tmp_path).daily(["AAPL"], DATE, DATE)


def test_action_overlay(tmp_path, authorized):
    path = tmp_path / "manual.csv"
    path.write_text(f"date,symbol,dividend,split\n{DATE},AAPL,1.5,2\n")
    history = History(tmp_path, actions=path, client=lambda *a, **k: httpx.Response(200, json=BAR))
    frame = history.daily(["AAPL"], DATE, DATE)
    assert frame.split[0] == 2 and frame.dividend[0] == 1.5
    with pytest.raises(ValueError, match="stage"):
        load_daily(next(tmp_path.rglob("*.parquet")))


@pytest.mark.parametrize(
    "page", [{}, {"next_page_token": 0}, {"next_page_token": ""}, {"next_page_token": "loop"}]
)
def test_bad_pagination(tmp_path, authorized, page, monkeypatch):
    monkeypatch.setattr("time.sleep", lambda _: None)
    history = History(tmp_path, client=lambda *a, **k: httpx.Response(200, json=page))
    with pytest.raises(ValueError, match="pagination"):
        list(history.pages("v1/corporate-actions", {}))


def test_action_window_and_auth(tmp_path, authorized):
    events = {
        "forward_splits": [dict(id="s", symbol="AAPL", ex_date=DATE, new_rate=3, old_rate=1)],
        "stock_mergers": [dict(id="m", symbol="AAPL", ex_date="2023-10-02")],
    }

    def get(url, params, headers, follow_redirects, **kw):
        assert url == "https://data.alpaca.markets/v1/corporate-actions"
        assert headers == {"APCA-API-KEY-ID": "test", "APCA-API-SECRET-KEY": "test"}
        assert not follow_redirects and params["data_quality"] == "all"
        return httpx.Response(200, json=dict(corporate_actions=events, next_page_token=None))

    history = History(tmp_path, client=get)
    start = pd.Timestamp(DATE)
    assert history.corporate(["AAPL"], start, start).split.tolist() == [3.0]
    with pytest.raises(ValueError, match="Unsupported action"):
        history.corporate(["AAPL"], start, pd.Timestamp("2023-10-02"))
    del events["stock_mergers"][0]["ex_date"]
    with pytest.raises(ValueError, match="Unknown ex-date"):
        history.corporate(["AAPL"], start, start)


def test_one_sided_quote_invalidates_previous(authorized, tmp_path):
    data = dict(quotes={"AAPL": [dict(QUOTE, ap=0, **{"as": 0}), QUOTE]}, next_page_token=None)
    history = History(tmp_path, client=lambda *a, **k: httpx.Response(200, json=data))
    records = list(history.records(["AAPL"], DATE + "T00:00Z", DATE + "T20:00Z", "quotes"))
    assert [record["type"] for record in records] == ["gap", "quote"]
    assert records[0]["timestamp"] == pd.Timestamp(SAMPLE["t"])
