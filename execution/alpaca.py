"""Alpaca adapter pinned to the paper API. No URL override, redirects or retries."""

import hashlib
import os
from datetime import datetime
from uuid import UUID

import httpx
from alpaca.trading.enums import OrderSide, TimeInForce
from alpaca.trading.requests import LimitOrderRequest

from . import Account, Intent, Quote, Report, Suspended, UNIVERSE

PAPER = "https://paper-api.alpaca.markets/v2"
DATA = "https://data.alpaca.markets/v2"


class AlpacaPaper:
    def __init__(self, *, paper: bool = False):
        if (
            paper is not True
            or os.getenv("QF_AUTHORIZE_PAPER") != "yes"
            or os.getenv("QF_MODE", "paper") != "paper"
        ):
            raise PermissionError("paper authorization missing")
        key = os.environ.get("ALPACA_PAPER_KEY")
        secret = os.environ.get("ALPACA_PAPER_SECRET")
        if not key or not secret:
            raise PermissionError("missing paper credentials")
        self._client = httpx.Client(
            headers={"APCA-API-KEY-ID": key, "APCA-API-SECRET-KEY": secret},
            timeout=5,
            follow_redirects=False,
        )

    def close(self):
        self._client.close()

    def _call(self, method, path, *, market=False, **options):
        url = (DATA if market else PAPER) + path
        response = self._client.request(method, url, **options)
        response.raise_for_status()
        return response.json() if method != "DELETE" else None

    def account(self):
        a = self._call("GET", "/account")
        if a["currency"] != "USD":
            raise Suspended("USD account required")
        positions = self._call("GET", "/positions")
        if any(p["side"] != "long" or p["asset_class"] != "us_equity" for p in positions):
            raise Suspended("unexpected positions")
        pending = self._call("GET", "/orders", params={"status": "open", "limit": 500})
        clock = self._call("GET", "/clock")
        return Account(
            hashlib.sha256(a["id"].encode()).hexdigest(),
            float(a["cash"]),
            float(a["equity"]),
            float(a["buying_power"]),
            sum(float(p["market_value"]) for p in positions),
            {p["symbol"]: float(p["qty"]) for p in positions},
            tuple(o["client_order_id"] for o in pending),
            clock["is_open"] is True,
            (
                a["status"] != "ACTIVE"
                or a["account_blocked"] is not False
                or a["trading_blocked"] is not False
                or a["trade_suspended_by_user"] is not False
            ),
        )

    def quote(self, symbol):
        if symbol not in UNIVERSE:
            raise Suspended("symbol not allowed")
        asset = self._call("GET", f"/assets/{symbol}")
        if (
            asset["class"] != "us_equity"
            or asset["status"] != "active"
            or asset["tradable"] is not True
            or asset["symbol"] != symbol
        ):
            raise Suspended("asset unavailable")
        q = self._call(
            "GET", f"/stocks/{symbol}/quotes/latest", market=True, params={"feed": "iex"}
        )["quote"]
        if not (int(q["bs"]) > 0 and int(q["as"]) > 0):
            raise Suspended("empty quote")
        return Quote(float(q["bp"]), float(q["ap"]), datetime.fromisoformat(q["t"]))

    def _by_id(self, client_id):
        return self._call(
            "GET", "/orders:by_client_order_id", params={"client_order_id": client_id}
        )

    @staticmethod
    def _report(row):
        if (
            row["side"] not in ("buy", "sell")
            or row["type"] != "limit"
            or row["time_in_force"] != "day"
            or row["extended_hours"] is not False
            or not float(row["qty"]).is_integer()
        ):
            raise Suspended("unexpected order type")
        qty = int(float(row["qty"])) * (1 if row["side"] == "buy" else -1)
        return Report(
            Intent(row["client_order_id"], row["symbol"], qty, float(row["limit_price"])),
            row["status"],
            float(row["filled_qty"]),
            float(row["filled_avg_price"] or 0),
        )

    def lookup(self, client_id):
        return self._report(self._by_id(client_id))

    def submit(self, intent):
        request = LimitOrderRequest(
            symbol=intent.symbol,
            qty=abs(intent.shares),
            side=OrderSide.BUY if intent.shares > 0 else OrderSide.SELL,
            time_in_force=TimeInForce.DAY,
            limit_price=intent.limit,
            client_order_id=intent.client_id,
        )
        payload = request.model_dump(mode="json", exclude_none=True)
        return self._report(self._call("POST", "/orders", json=payload))

    def cancel(self, client_id):
        row = self._by_id(client_id)
        if row["client_order_id"] != client_id:
            raise Suspended("order identity mismatch")
        self._call("DELETE", f"/orders/{UUID(row['id'])}")
