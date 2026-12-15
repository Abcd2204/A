from dataclasses import replace
from datetime import UTC, datetime, timedelta

import pytest

from execution import (
    OMS,
    Account,
    Quote,
    Report,
    Suspended,
    TERMINAL,
    monitor,
    request_stop,
)
from execution.__main__ import main
from execution.alpaca import AlpacaPaper

NOW = datetime(2025, 1, 3, 18, tzinfo=UTC)


class Venue:
    """Deterministic paper venue. No credentials or networking."""

    def __init__(self):
        self.snapshot = Account("unit", 10000, 10000, 20000, 0, {}, (), True, False)
        self.now = NOW
        self.orders = {}
        self.sent = 0
        self.timeout = False
        self.cancel_timeout = False
        self.reject = False

    def account(self):
        ids = tuple(k for k, v in self.orders.items() if v.status not in TERMINAL)
        return replace(self.snapshot, open_ids=ids)

    def quote(self, symbol):
        return Quote(99.99, 100, self.now)

    def submit(self, intent):
        self.sent += 1
        report = Report(intent, "rejected" if self.reject else "new", 0, 0)
        self.orders[intent.client_id] = report
        if self.timeout:
            raise TimeoutError("never expose response content")
        return report

    def lookup(self, cid):
        return self.orders[cid]

    def cancel(self, cid):
        if self.cancel_timeout:
            raise TimeoutError
        self.orders[cid] = replace(self.orders[cid], status="canceled")

    def fill(self, cid, n):
        r = self.orders[cid]
        status = "filled" if n == abs(r.intent.shares) else "partially_filled"
        self.orders[cid] = replace(r, status=status, filled=n, average=r.intent.limit)
        diff = (n - r.filled) * (1 if r.intent.shares > 0 else -1)
        cash = self.snapshot.cash - diff * r.intent.limit
        pos = self.snapshot.positions.get("SPY", 0) + diff
        self.snapshot = replace(
            self.snapshot,
            positions={"SPY": pos} if pos else {},
            cash=cash,
            equity=cash + pos * 100,
            exposure=pos * 100,
        )


@pytest.fixture
def service(tmp_path):
    b = Venue()
    return OMS(b, tmp_path / "journal.sqlite", lambda: b.now)


def test_timeout_reconcile_no_resubmit_after_restart(service):
    b = service.broker
    b.timeout = True
    with pytest.raises(Suspended, match="reconciliation required"):
        service.order("a", "SPY", 100)
    snapshot = monitor(service.path)
    assert not snapshot["reconciled"]
    assert snapshot["error"] == "TimeoutError"
    assert "never expose" not in str(snapshot)
    cid = next(iter(b.orders))
    assert snapshot["orders"][cid]["status"] == "unknown"
    restart = OMS(b, service.path, service.clock)
    assert restart.order("a", "SPY", 100)["intent"]["shares"] == 12
    with pytest.raises(Suspended):
        restart.order("b", "SPY", 1)
    assert b.sent == 1
    # A permanently missing remote order cannot be inferred canceled.
    b.orders.clear()
    with pytest.raises(Suspended):
        restart.order("new_id", "SPY", 1)
    assert b.sent == 1


def test_partial_fills_cancel_and_settlement(service):
    b = service.broker
    cid = service.order("a", "SPY", 4)["intent"]["client_id"]
    b.fill(cid, 2)
    state = service.refresh()
    assert state["pending"] == 200 and state["available"] == 9600
    assert state["orders"][cid]["status"] == "partially_filled"
    assert service.cancel(cid)["account"]["positions"] == {"SPY": 2}
    sell = service.order("b", "SPY", -4)["intent"]
    assert sell["shares"] == -2
    b.fill(sell["client_id"], 2)
    assert service.sync()["available"] == 9800
    b.now += timedelta(days=3)
    assert service.sync()["unsettled"] == 199.98
    b.now += timedelta(hours=4)
    assert service.sync()["unsettled"] == 0


def test_stop_durable_and_never_claims_flat(service):
    b = service.broker
    cid = service.order("a", "SPY", 4)["intent"]["client_id"]
    b.fill(cid, 1)
    request_stop(service.path)
    b.cancel_timeout = True
    with pytest.raises(Suspended):
        service.refresh()
    assert monitor(service.path)["halted"]
    b.cancel_timeout = False
    state = service.refresh()
    assert state["orders"][cid]["status"] == "canceled"
    assert state["account"]["positions"] == {"SPY": 1}
    with pytest.raises(Suspended):
        OMS(b, service.path, service.clock).order("b", "SPY", 1)
    assert b.sent == 1


def test_loss_latch_cancels_orders(service):
    b = service.broker
    cid = service.order("a", "SPY", 12)["intent"]["client_id"]
    b.fill(cid, 11)
    b.snapshot = replace(b.snapshot, equity=9000, exposure=100)
    state = service.refresh()
    assert state["halted"] and state["orders"][cid]["status"] == "canceled"


def test_cash_mismatch_blocks_and_recovers(service):
    b = service.broker
    service.refresh()
    original = b.snapshot
    b.snapshot = replace(original, cash=9000, equity=9000)
    with pytest.raises(Suspended):
        service.order("a", "SPY", 1)
    assert b.sent == 0 and not monitor(service.path)["reconciled"]
    b.snapshot = original
    assert service.refresh()["reconciled"]


def test_rejection_is_terminal(service):
    b = service.broker
    b.reject = True
    assert service.order("a", "SPY", 1)["status"] == "rejected"
    assert service.order("a", "SPY", 1)["status"] == "rejected"
    state = service.refresh()
    assert state["account"]["positions"] == {}
    assert state["account"]["cash"] == state["available"] == 10000
    assert state["pending"] == 0
    assert b.sent == 1


def test_malformed_report_fails_closed(service):
    b = service.broker
    cid = service.order("a", "SPY", 3)["intent"]["client_id"]
    b.orders[cid] = replace(b.orders[cid], status="filled", filled=4, average=100)
    with pytest.raises(Suspended):
        service.order("b", "SPY", 1)
    assert b.sent == 1


def test_broker_restriction_and_unknown_symbol(service):
    service.broker.snapshot = replace(service.broker.snapshot, restricted=True)
    with pytest.raises(Suspended):
        service.order("a", "SPY", 4)
    with pytest.raises(ValueError):
        service.order("a", "TQQQ", 5)
    assert service.broker.sent == 0


def test_no_live_or_implicit_paper(monkeypatch):
    monkeypatch.setenv("QF_AUTHORIZE_PAPER", "yes")
    with pytest.raises(PermissionError):
        AlpacaPaper()
    monkeypatch.setenv("QF_MODE", "live")
    with pytest.raises(PermissionError):
        AlpacaPaper(paper=True)
    with pytest.raises(SystemExit):
        main(["order"])
    with pytest.raises(SystemExit):
        main(["--live"])


def test_transport_is_paper_only_and_rate_limit_never_retries(monkeypatch, service):
    import httpx

    monkeypatch.setenv("QF_AUTHORIZE_PAPER", "yes")
    monkeypatch.setenv("QF_MODE", "paper")
    for name in ("ALPACA_PAPER_KEY", "ALPACA_PAPER_SECRET"):
        monkeypatch.setenv(name, "placeholder")
    calls = []

    def mock(client, method, url, **options):
        calls.append((method, url))
        return httpx.Response(429, request=httpx.Request(method, url))

    monkeypatch.setattr(httpx.Client, "request", mock)
    broker = AlpacaPaper(paper=True)
    service.broker.submit = broker.submit
    with pytest.raises(Suspended):
        service.order("a", "SPY", 1)
    assert calls == [("POST", "https://paper-api.alpaca.markets/v2/orders")]
    broker.close()


def test_rebalance_requires_authorized_current_panel(service, monkeypatch):
    import pandas as pd
    import numpy as np
    from exchange_calendars import get_calendar
    from execution import rebalance

    sessions = get_calendar("XNYS").sessions_in_range("2024-08-01", "2025-01-02")
    price = np.linspace(80.0, 100.0, len(sessions))
    df = pd.DataFrame(
        dict(
            date=sessions,
            symbol="SPY",
            open=price,
            high=price + 1,
            low=price - 1,
            close=price,
            volume=1_000_000,
            dividend=0.0,
            split=1.0,
        )
    )
    monkeypatch.setattr(rebalance, "load_daily", lambda _: df)
    with pytest.raises(Suspended):
        rebalance.rebalance(service, "mock")
    df.attrs["source"] = "alpaca-iex"
    first = rebalance.rebalance(service, "mock")
    cid = first["intent"]["client_id"]
    assert first["intent"]["shares"] == 12
    service.broker.fill(cid, 12)
    assert rebalance.rebalance(service, "mock") == {"status": "no_action"}
    service.broker.now += timedelta(days=3)
    with pytest.raises(Suspended):
        rebalance.rebalance(service, "mock")
    assert service.broker.sent == 1


def test_position_mismatch_and_loss_accounting(service):
    b = service.broker
    cid = service.order("a", "SPY", 3)["intent"]["client_id"]
    b.fill(cid, 3)
    b.snapshot = replace(b.snapshot, exposure=292, equity=9992)
    assert service.sync()["unrealized_pnl"] == -8
    cid = service.order("b", "SPY", -2)["intent"]["client_id"]
    b.fill(cid, 2)
    assert service.sync()["realized_pnl"] == pytest.approx(-0.02)
    b.snapshot = replace(b.snapshot, positions={"SPY": 2})
    with pytest.raises(Suspended):
        service.sync()


def test_mock_paper_http_order_and_cancel(monkeypatch, tmp_path):
    import httpx

    monkeypatch.setenv("QF_AUTHORIZE_PAPER", "yes")
    monkeypatch.setenv("QF_MODE", "paper")
    for name in ("ALPACA_PAPER_KEY", "ALPACA_PAPER_SECRET"):
        monkeypatch.setenv(name, "placeholder")
    orders = []

    def mock(client, method, url, **options):
        req = httpx.Request(method, url)
        assert req.url.host in ("paper-api.alpaca.markets", "data.alpaca.markets")
        match method, req.url.path:
            case "GET", "/v2/account":
                response = dict(
                    id="unit",
                    currency="USD",
                    status="ACTIVE",
                    account_blocked=False,
                    trading_blocked=False,
                    trade_suspended_by_user=False,
                    equity="10000",
                    cash="10000",
                    buying_power="100000",
                )
            case "GET", "/v2/clock":
                response = dict(is_open=True)
            case "GET", "/v2/assets/SPY":
                response = {
                    "class": "us_equity",
                    "symbol": "SPY",
                    "status": "active",
                    "tradable": True,
                }
            case "GET", "/v2/stocks/SPY/quotes/latest":
                assert options["params"]["feed"] == "iex"
                response = {
                    "quote": {"ap": 100, "bp": 99.9, "as": 10, "bs": 4, "t": NOW.isoformat()}
                }
            case "GET", "/v2/positions":
                response = []
            case "GET", "/v2/orders":
                response = [r for r in orders if r["status"] == "new"]
            case "POST", "/v2/orders":
                response = dict(
                    **options["json"],
                    id="338fb798-b5e9-4d07-8c47-80492a3c43ea",
                    status="new",
                    extended_hours=False,
                    filled_qty="0",
                    filled_avg_price=None,
                )
                orders.append(response)
            case "GET", "/v2/orders:by_client_order_id":
                response = orders[0]
            case "DELETE", "/v2/orders/338fb798-b5e9-4d07-8c47-80492a3c43ea":
                orders[0]["status"] = "canceled"
                return httpx.Response(204, request=req)
            case _:
                pytest.fail("unexpected endpoint")
        return httpx.Response(200, json=response, request=req)

    monkeypatch.setattr(httpx.Client, "request", mock)
    broker = AlpacaPaper(paper=True)
    oms = OMS(broker, tmp_path / "paper.sqlite", lambda: NOW)
    cid = oms.order("first", "SPY", 5)["intent"]["client_id"]
    assert len(orders) == 1
    assert oms.stop()["orders"][cid]["status"] == "canceled"
    broker.close()


def test_cross_process_stop_blocks_buys_and_liquidation(service):
    import subprocess
    import sys

    cid = service.order("hold", "SPY", 1)["intent"]["client_id"]
    service.broker.fill(cid, 1)
    service.stop()
    code = """
import sys
from datetime import UTC, datetime
from unittest.mock import Mock
from execution import OMS, Account, Suspended
venue=Mock()
venue.account.return_value=Account("unit",9900,10000,20000,100,{"SPY":1},(),True,False)
oms=OMS(venue,sys.argv[1],clock=lambda: datetime(2025,1,3,19,tzinfo=UTC))
assert oms.refresh()["halted"]
for key,q in [("addition",1),("liquidation",-1)]:
    try:
        oms.order(key,"SPY",q)
    except Suspended:
        pass
    else:
        raise AssertionError("Latched account must reject new requests")
venue.quote.assert_not_called()
venue.submit.assert_not_called()
"""
    subprocess.run([sys.executable, "-c", code, str(service.path)], check=True, timeout=30)
    service.broker.now += timedelta(hours=2)
    assert service.sync()["account"]["positions"] == {"SPY": 1}
