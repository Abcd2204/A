"""Read-only IEX stream. No retries on explicit broker errors."""

import asyncio
import json
import logging
import math

from websockets.asyncio.client import connect
from websockets.exceptions import ConnectionClosed

from .alpaca import credentials
from data.validation import check_symbols, utc


def tick(row, feed):
    result = dict(symbol=row["S"], timestamp=utc(row["t"]), feed=feed)
    if row["T"] == "q":
        values = dict(bid=row["bp"], ask=row["ap"], bid_size=row["bs"], ask_size=row["as"])
        # Alpaca includes one-sided quotes with a zero price and zero size.
        # Invalidate any previous two-sided quote, never synthesize the other side.
        if (row["ap"], row["as"]) == (0, 0) or (row["bp"], row["bs"]) == (0, 0):
            return dict(result, type="gap", reason="one-sided quote")
        if values["ask"] < values["bid"]:
            raise ValueError("Crossed market")
        result["type"] = "quote"
    elif row["T"] == "t":
        values = dict(price=row["p"], size=row["s"])
        result.update(type="trade", trade_id=row["i"])
    else:
        raise ValueError("Unexpected message type")
    if not all(isinstance(v, (int, float)) and math.isfinite(v) and v > 0 for v in values.values()):
        raise ValueError("Invalid tick")
    return dict(result, **values)


async def stream(symbols, *, connector=connect):
    """Yield validated ticks and explicit gap markers on reconnect or corrections."""
    check_symbols(symbols)
    if len(symbols) > 30:
        raise ValueError("Basic stream allows at most 30 symbols")
    key, secret = credentials()
    # No per-frame debug writes with authentication payloads.
    logger = logging.Logger("iex", logging.WARNING)
    for attempt in range(6):
        try:
            async with connector(
                "wss://stream.data.alpaca.markets/v2/iex",
                logger=logger,
                open_timeout=10,
                ping_timeout=15,
            ) as ws:
                if json.loads(await asyncio.wait_for(ws.recv(), 5)) != [
                    dict(T="success", msg="connected")
                ]:
                    raise RuntimeError("Stream unavailable")
                await ws.send(json.dumps(dict(action="auth", key=key, secret=secret)))
                if json.loads(await asyncio.wait_for(ws.recv(), 5)) != [
                    dict(T="success", msg="authenticated")
                ]:
                    raise RuntimeError("Market stream authentication failed")
                await ws.send(json.dumps(dict(action="subscribe", quotes=symbols, trades=symbols)))
                async for msg in ws:
                    for row in json.loads(msg):
                        if row["T"] == "error":
                            raise RuntimeError("Stream refused request")
                        if row["T"] == "subscription":
                            if set(row["quotes"]) != set(symbols) or set(row["trades"]) != set(
                                symbols
                            ):
                                raise RuntimeError("Incomplete subscription")
                        elif row["T"] in {"t", "q"} and row["S"] in symbols:
                            try:
                                event = tick(row, "realtime-iex")
                            except ValueError:
                                event = {"type": "gap", "reason": "invalid tick"}
                            yield event
                        else:
                            yield {"type": "gap", "reason": "unhandled correction or message"}
        except (OSError, TimeoutError, ConnectionClosed):
            pass
        yield {"type": "gap", "reason": "disconnected"}
        if attempt < 5:
            await asyncio.sleep(2**attempt)
    raise RuntimeError("IEX reconnect limit reached")
