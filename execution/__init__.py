"""Broker-independent order management. No automatic retries of side effects."""

from __future__ import annotations

import hashlib
import json
import re
import sqlite3
from contextlib import contextmanager
from dataclasses import asdict, dataclass
from datetime import UTC, datetime
from math import floor, isfinite
from pathlib import Path
from time import monotonic
from typing import Protocol

from risk import NY, RiskEngine

DEFAULT = "var/paper.sqlite"
UNIVERSE = frozenset(
    "SPY QQQ IWM DIA AAPL MSFT NVDA AMZN GOOGL META XLF XLK XLE XLV TLT GLD".split()
)
TERMINAL = {"rejected", "filled", "expired", "canceled"}
PENDING = {
    "new",
    "accepted",
    "pending_new",
    "partially_filled",
    "pending_cancel",
    "accepted_for_bidding",
}


@dataclass(frozen=True)
class Account:
    fingerprint: str
    cash: float
    equity: float
    buying_power: float
    exposure: float
    positions: dict[str, float]
    open_ids: tuple[str, ...]
    market_open: bool
    restricted: bool


@dataclass(frozen=True)
class Quote:
    bid: float
    ask: float
    at: datetime


@dataclass(frozen=True)
class Intent:
    client_id: str
    symbol: str
    shares: int
    limit: float


@dataclass(frozen=True)
class Report:
    intent: Intent
    status: str
    filled: float
    average: float


class Broker(Protocol):
    """Adapter for a dedicated paper account. Submit must make at most one attempt."""

    def account(self) -> Account: ...
    def quote(self, symbol: str) -> Quote: ...
    def lookup(self, client_id: str) -> Report: ...
    def submit(self, intent: Intent) -> Report: ...
    def cancel(self, client_id: str) -> None: ...


class Suspended(RuntimeError):
    """No new orders until a successful reconciliation."""


@contextmanager
def _transaction(path):
    Path(path).parent.mkdir(parents=True, exist_ok=True)
    db = sqlite3.connect(path, timeout=60)
    try:
        with db:
            db.execute("BEGIN IMMEDIATE")
            db.execute("CREATE TABLE IF NOT EXISTS snapshot (id INTEGER PRIMARY KEY, value TEXT)")
            db.execute("CREATE TABLE IF NOT EXISTS audit (at TEXT,event TEXT,client TEXT)")
            row = db.execute("SELECT value FROM snapshot WHERE id=1").fetchone()
            state = (
                json.loads(row[0])
                if row
                else dict(
                    halted=False,
                    reconciled=False,
                    mode="paper",
                    account=None,
                    orders={},
                    error=None,
                )
            )

            def audit(event, client=None):
                db.execute(
                    "INSERT INTO audit VALUES(?,?,?)",
                    (datetime.now(UTC).isoformat(), event, client),
                )

            yield state, audit
            db.execute("REPLACE INTO snapshot VALUES (1,?)", (json.dumps(state, allow_nan=False),))
    finally:
        db.close()


def client_id(key: str) -> str:
    return "qf-" + hashlib.sha256(key.encode()).hexdigest()[:32]


def monitor(path=DEFAULT) -> dict:
    """Last observation, never a guarantee that the broker state is current."""
    with _transaction(path) as (state, _):
        return state


def request_stop(path=DEFAULT) -> dict:
    """Persist a non-resetting latch even when the broker is disconnected."""
    with _transaction(path) as (state, audit):
        state.update(halted=True, reconciled=False)
        audit("STOP_REQUESTED")
        return state


def _engine(state):
    engine = RiskEngine(state["initial"])
    if "peak" in state:
        engine.peak = state["peak"]
        engine.equity = state["last_equity"]
        engine.bases = state["bases"]
        engine.at = datetime.fromisoformat(state["as_of"])
        engine.recent = [datetime.fromisoformat(t) for t in state["recent"]]
    engine.halted = state["halted"]
    return engine


def _save(state, engine):
    state.update(
        peak=engine.peak,
        last_equity=engine.equity,
        bases=engine.bases,
        recent=[t.isoformat() for t in engine.recent],
        as_of=engine.at.isoformat(),
        halted=engine.halted,
        drawdown=engine.drawdown,
        losses=engine.losses,
        initial_loss=max(0, 1 - engine.equity / engine.initial),
    )


def _update(row, report, now):
    if (
        asdict(report.intent) != row["intent"]
        or report.status not in TERMINAL | PENDING
        or not row["filled"] <= report.filled <= abs(report.intent.shares)
        or not isfinite(report.average)
        or report.average < 0
        or (report.filled and report.average <= 0)
        or (report.status == "filled") != (report.filled == abs(report.intent.shares))
        or (report.status == "rejected" and report.filled)
        or (report.status == "partially_filled" and not report.filled)
        or (report.filled and (report.average - report.intent.limit) * report.intent.shares > 1e-6)
    ):
        raise Suspended("invalid broker report")
    if report.filled > row["filled"]:
        # Observation may be later than execution. Delay access to all proceeds conservatively.
        row["last_fill"] = now.isoformat()
    row.update(status=report.status, filled=report.filled, average=report.average)


def _reconcile(state, account, now):
    numbers = [
        account.cash,
        account.equity,
        account.buying_power,
        account.exposure,
        *account.positions.values(),
    ]
    if (
        not all(isfinite(x) and x >= 0 for x in numbers)
        or abs(account.cash + account.exposure - account.equity) > max(0.05, account.equity * 0.001)
        or (account.positions and account.exposure <= 0)
        or not account.fingerprint
        or not set(account.positions) <= UNIVERSE
    ):
        raise Suspended("unsupported account state")
    if "initial" not in state:
        if account.positions or account.open_ids or account.cash <= 0:
            raise Suspended("dedicated flat account required")
        state.update(initial=account.cash, fingerprint=account.fingerprint)
    if state["fingerprint"] != account.fingerprint:
        raise Suspended("account mismatch")
    expected = state["initial"]
    positions = {}
    basis = {}
    realized = 0.0
    unsettled = pending = 0.0
    working = set()
    for cid, row in state["orders"].items():
        intent = Intent(**row["intent"])
        qty = row["filled"] * (1 if intent.shares > 0 else -1)
        symbol = intent.symbol
        held = positions.get(symbol, 0)
        if qty < 0:
            if held < -qty:
                raise Suspended("unsupported short position")
            unit = basis[symbol] / held
            realized += -qty * (row["average"] - unit)
            basis[symbol] += qty * unit
        else:
            basis[symbol] = basis.get(symbol, 0) + qty * row["average"]
        positions[symbol] = held + qty
        expected -= qty * row["average"]
        if qty < 0:
            import pandas as pd
            from backtesting import settlement_date
            from data.validation import calendar

            session = datetime.fromisoformat(row["last_fill"]).astimezone(NY).date()
            cal = calendar()
            settle = settlement_date(pd.Timestamp(session))
            if now < cal.session_close(settle).to_pydatetime():
                unsettled -= qty * row["average"]
        if row["status"] not in TERMINAL:
            working.add(cid)
            pending += max(0, intent.shares - qty) * intent.limit
    positions = {s: v for s, v in positions.items() if v}
    if (
        positions != account.positions
        or abs(account.cash - expected) > 0.02
        or working != set(account.open_ids)
        or len(working) != len(account.open_ids)
    ):
        raise Suspended("position, cash or open orders disagree")
    state.update(
        realized_pnl=realized,
        unrealized_pnl=account.exposure - sum(basis.values()),
        unsettled=unsettled,
        pending=pending,
        available=max(0, min(account.buying_power, account.cash - unsettled - pending)),
    )


class OMS:
    """Serialized, durable intent journal. Only allow one outstanding order at a time."""

    def __init__(self, broker: Broker, path=DEFAULT, clock=lambda: datetime.now(UTC)):
        self.broker, self.path, self.clock = broker, path, clock

    @contextmanager
    def _guard(self):
        failure = False
        with _transaction(self.path) as (state, audit):
            try:
                yield state, audit
            except Exception as exc:
                failure = True
                state.update(error=type(exc).__name__, reconciled=False)
                audit("SUSPENDED")
        if failure:
            raise Suspended("paper reconciliation required")

    def sync(self):
        with self._guard() as (state, audit):
            now = self.clock()
            for cid, row in state["orders"].items():
                if row["status"] not in TERMINAL:
                    before = (row["status"], row["filled"])
                    _update(row, self.broker.lookup(cid), now)
                    if before != (row["status"], row["filled"]):
                        audit(f"{row['status']}:{row['filled']}", cid)
            started = self.clock()
            account = self.broker.account()
            now = self.clock()
            # Persist an observation separately from verified balances, even on mismatch.
            if all(
                isfinite(n)
                for n in (
                    account.equity,
                    account.cash,
                    account.exposure,
                    account.buying_power,
                    *account.positions.values(),
                )
            ):
                state["account"] = asdict(account)
                state["observed_at"] = now.isoformat()
            if not 0 <= (now - started).total_seconds() <= 10:
                raise Suspended("stale account response")
            _reconcile(state, account, now)
            engine = _engine(state)
            state["risk"] = engine.mark(now, account.equity)
            _save(state, engine)
            state.update(reconciled=True, error=None)
            audit("RECONCILED")
        return state

    def cancel(self, cid):
        with self._guard() as (state, audit):
            row = state["orders"][cid]
            if row["status"] not in TERMINAL | {"pending_cancel"}:
                state["reconciled"] = False
                self.broker.cancel(cid)
                audit("CANCEL_REQUESTED", cid)
        return self.sync()

    def stop(self):
        request_stop(self.path)
        return self.refresh()

    def refresh(self):
        """Reconcile and request cancellation. Never assume an accepted cancellation filled."""
        try:
            state = self.sync()
        finally:
            snapshot = monitor(self.path)
            if snapshot["halted"] or snapshot.get("risk") == "pause":
                for cid, row in snapshot["orders"].items():
                    if row["status"] not in TERMINAL | {"pending_cancel"} and (
                        snapshot["halted"] or row["intent"]["shares"] > 0
                    ):
                        state = self.cancel(cid)
        return state

    def order(self, key: str, symbol: str, shares: int):
        if (
            not re.fullmatch(r"[A-Za-z0-9_-]{1,64}", key)
            or symbol not in UNIVERSE
            or type(shares) is not int
            or not 0 < abs(shares) <= 1_000_000
        ):
            raise ValueError("unsupported order")
        cid = client_id(key)
        self.refresh()
        with self._guard() as (state, audit):
            if cid in state["orders"]:
                existing = state["orders"][cid]
                if existing["requested"] != shares or existing["intent"]["symbol"] != symbol:
                    raise Suspended("intent collision")
                return existing
            acct = Account(**state["account"])
            if (
                not state["reconciled"]
                or state["halted"]
                or acct.open_ids
                or not acct.market_open
                or acct.restricted
            ):
                raise Suspended("orders suspended")
            quote = self.broker.quote(symbol)
            now = self.clock()
            if (
                not (1 <= quote.bid <= quote.ask and isfinite(quote.ask))
                or (now - datetime.fromisoformat(state["as_of"])).total_seconds() > 10
            ):
                raise Suspended("invalid or stale snapshot")
            limit = round(quote.ask if shares > 0 else quote.bid, 2)
            engine = _engine(state)
            qty, reason = engine.check(
                symbol,
                shares,
                limit,
                now,
                state["available"],
                acct.equity,
                acct.exposure,
                acct.positions.get(symbol, 0),
                pending=state["pending"],
                age_seconds=(now - quote.at).total_seconds(),
                spread_bps=(quote.ask / quote.bid - 1) * 10000,
                client_id=cid,
            )
            whole = floor(abs(qty)) * (1 if shares > 0 else -1)
            if not whole:
                audit("DENIED:" + reason, cid)
                return {"status": "denied", "reason": reason}
            _save(state, engine)
            intent = Intent(cid, symbol, whole, limit)
            row = dict(
                intent=asdict(intent), requested=shares, status="unknown", filled=0, average=0
            )
            state["orders"][cid] = row
            state["pending"] = max(0, whole) * limit
            state["available"] = max(0, state["available"] - state["pending"])
            state["reconciled"] = False
            audit("RESERVED", cid)
        # Commit reservation BEFORE the network call. Crashes leave an ambiguous order.
        with self._guard() as (state, audit):
            row = state["orders"][cid]
            elapsed = (self.clock() - now).total_seconds()
            if (
                state["halted"]
                or not 0 <= elapsed <= 5
                or row["status"] != "unknown"
                or (self.clock() - quote.at).total_seconds() > engine.limits.max_age_seconds
            ):
                if row["status"] != "unknown":
                    raise Suspended("state changed before send")
                row["status"] = "canceled"
                audit("ABORT_BEFORE_SEND", cid)
                return row
            start = monotonic()
            response = self.broker.submit(intent)
            row["latency_ms"] = round((monotonic() - start) * 1000, 2)
            _update(row, response, self.clock())
            state["pending"] = (
                0 if row["status"] in TERMINAL else max(0, whole - row["filled"]) * limit
            )
            audit(row["status"], cid)
        return row
