"""Supervised daily strategy bridge. This never searches for or promotes a candidate."""

import math

from exchange_calendars import get_calendar

from data import validate
from data.storage import load_daily
from risk import NY
from strategies import signals

from . import OMS, Suspended, UNIVERSE, client_id


def rebalance(oms: OMS, path):
    """Send at most one order from a fixed, preselected SMA(60) baseline."""
    df = load_daily(path)
    validate(df)
    if df.attrs.get("source") != "alpaca-iex" or not set(df.symbol) <= UNIVERSE:
        raise Suspended("paper requires an authorized Alpaca IEX daily panel")
    cal = get_calendar("XNYS")
    today = oms.clock().astimezone(NY).date()
    if (
        not cal.is_session(today)
        or df.date.max() != cal.previous_session(today)
        or df.date.nunique() < 61
    ):
        raise Suspended("prior session data and at least 61 sessions required")
    weights = signals(df, "sma", lookback=60, rebalance=1).iloc[-1]
    close = df[df.date == df.date.max()].set_index("symbol").close
    state = oms.refresh()
    acct = state["account"]
    if not acct["market_open"] or acct["restricted"] or acct["open_ids"] or state["halted"]:
        raise Suspended("check session, permissions and pending orders")
    if not set(acct["positions"]) <= set(weights.index):
        raise Suspended("missing holdings in universe")
    # Submit reductions first. A partially filled or canceled order is never topped up
    # by generating a new client ID. The operator must reconcile the original.
    candidates = []
    for symbol, w in weights.items():
        key = f"sma60-{today}-{symbol}"
        cid = client_id(key)
        if cid in state["orders"]:
            continue
        held = acct["positions"].get(symbol, 0)
        if not float(held).is_integer():
            raise Suspended("unsupported fractional holding")
        target = math.floor(acct["equity"] * w / close[symbol])
        delta = target - int(held)
        if delta and (delta < 0 or state["risk"] != "pause"):
            candidates.append((delta, symbol, key))
    if not candidates:
        return {"status": "no_action"}
    delta, symbol, key = min(candidates)
    return oms.order(key, symbol, delta)
