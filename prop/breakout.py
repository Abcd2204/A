"""First range break. Scanner inputs are completed OHLCV bars and prior volumes only."""
from collections import defaultdict, deque
from dataclasses import dataclass
from statistics import median

from data.validation import calendar
from prop.opening_pressure import stop_points
from prop.vwap_reclaim import HISTORY, Ticket, Trigger, price_ticket, quarter


@dataclass(frozen=True)
class Signal:
    trigger: Trigger
    close: float
    prior_high: float
    volume: float
    baseline: float | None
    prior_days: int


@dataclass(frozen=True)
class Candidate:
    # .reclaim is the replay engine's first price candidate with a relative volume.
    reclaim: Ticket | None
    evidence: Signal | None


def grid(length, step=5):
    if length not in (195, 375) or step not in (5, 60):
        raise ValueError("Expected a complete session and a registered interval")
    return range(30, length - 44, step)


def inspect(window, slot, history):
    """29 bars ending at decision time. No fill price, target or exit is visible."""
    if len(window) != 29 or len(history) > HISTORY:
        raise ValueError("Incorrect observation length")
    close = window[-1][3]
    level = max(b[1] for b in window[-21:-1])
    if close <= level:
        return None
    volume = sum(b[4] for b in window[-5:])
    base = median(history) if len(history) == HISTORY else None
    relative = volume / base if base is not None else None
    return Signal(Trigger(slot, stop_points(window), relative), close, level,
                  volume, base, len(history))


def scan(bars, histories):
    """A failed volume test does not allow the scanner to try a later breakout."""
    found = {5: None, 60: None}
    for slot in grid(len(bars)):
        if found[5] is not None and slot % 60 != 30:
            continue
        current = inspect(bars[slot-30:slot-1], slot, histories.get(slot, ()))
        if current is None:
            continue
        if found[5] is None:
            found[5] = current
        if slot % 60 == 30:
            found[60] = current
            break
    return found


def prepare(data):
    """Read pinned, timestamp-validated, gap-screened sessions in chronological order."""
    if not data or list(data) != sorted(data) or any(d.year == 2024 for d in data):
        raise ValueError("Sealed, empty or unordered panel")
    index = calendar().sessions
    previous = None
    histories = defaultdict(lambda: deque(maxlen=HISTORY))
    book = {}
    for day, bars in data.items():
        pos = index.get_loc(str(day))
        if previous != (pos - 1, quarter(day)):
            histories.clear()
        previous = pos, quarter(day)
        found = scan(bars, histories)
        prices = tuple(b[:4] for b in bars)
        book[day] = {
            step: Candidate(price_ticket(prices, s.trigger) if s else None, s)
            for step, s in found.items()
        }
        # Update ALL eligible slots after deciding, including days with no signal.
        for slot in grid(len(bars)):
            histories[slot].append(sum(x[4] for x in bars[slot-6:slot-1]))
    return book
