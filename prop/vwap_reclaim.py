"""A fixed VWAP reclaim and same-clock volume filter. No fitted price forecast."""
from collections import defaultdict, deque
from dataclasses import dataclass
from datetime import date, timedelta
from math import floor, isfinite
from statistics import median

from data.validation import calendar
from prop.micro_proxy import Idea, POINT, TICK, path, setup
from prop.mnq_risk import size

SLOTS = (30, 90, 150, 210, 270, 330)
HISTORY = 20


def quarter(d):
    """Conservative reset proxy on Monday of the third-Friday week, not a verified roll."""
    month = (d.month + 2) // 3 * 3
    start = date(d.year, month, 15)
    monday = start + timedelta(days=(4 - start.weekday()) % 7 - 4)
    return 4 * d.year + month // 3 + int(d >= monday)


def vwap(bars):
    numerator = total = 0.
    marks = []
    for op, hi, lo, close, volume in bars:
        if (not all(isfinite(x) and x > 0 for x in (op, hi, lo, close, volume))
                or min(op, close) < lo or max(op, close) > hi):
            raise ValueError("Invalid OHLCV")
        numerator += (hi + lo + close) * volume
        total += volume
        marks.append(numerator / (3 * total))
    return marks


def reclaimed(prices, marks):
    if len(prices) != len(marks) or len(prices) < 10:
        raise ValueError("Expected aligned observations")
    return (all(prices[i] > marks[i] for i in (-2, -1))
            and any(prices[i] < marks[i] for i in range(-10, -2)))


@dataclass(frozen=True)
class Trigger:
    slot: int
    width: float
    relative: float | None


def decide(bars, history):
    """Use only completed bars. slot 30 means 09:59 decision and 10:01 earliest fill."""
    options = []
    first = None
    for slot in SLOTS:
        if slot + 2 >= len(bars):
            break
        prefix = bars[:slot-1]
        last = prefix[-29:]
        span = max(x[1] for x in last) - min(x[2] for x in last)
        width = max(10., floor(.5 * span / TICK) * TICK)
        h = history.get(slot, ())
        volume = sum(x[4] for x in last[-5:])
        relative = volume / median(h) if len(h) == HISTORY and min(h) > 0 else None
        candidate = Trigger(slot, width, relative)
        options.append(candidate)
        if first is None and reclaimed([x[3] for x in prefix], vwap(prefix)):
            first = candidate
    return first, options


@dataclass(frozen=True)
class Ticket:
    trigger: Trigger
    # Simulated prices and outcomes are consulted only after size is fixed.
    fills: dict


def price_ticket(ohlc, trigger):
    if trigger is None:
        return None
    fills = {}
    for delay in (0, 1):
        i = trigger.slot + delay
        idea = Idea(ohlc[i][0], tuple(ohlc[i:-1]), ohlc[-1][0], trigger.width)
        for cost in (1, 2):
            fills[cost, delay] = (idea.entry, path(idea, cost))
    return Ticket(trigger, fills)


def upside(bars, options, mode, delay=0):
    """Gross hindsight upper bound only. No stop enforcement or fees on exits."""
    gains = [0.]
    for signal in options:
        qty = size(signal.width, 125., mode=mode)
        i = signal.slot + delay
        gains.append(qty * POINT * (max(x[1] for x in bars[i:]) - bars[i][0]))
    return max(gains)


@dataclass(frozen=True)
class Session:
    reclaim: Ticket | None
    recovery: Ticket | None
    timed: Ticket
    bounds: tuple
    random_rate: float


def prepare(data):
    """Day boundaries reset VWAP. No fitting through missing sessions or held-out years."""
    if not data or list(data) != sorted(data) or any(d.year == 2024 for d in data):
        raise ValueError("Unordered, empty or sealed data")
    index = calendar().sessions
    previous = None
    volumes = defaultdict(lambda: deque(maxlen=HISTORY))
    prior_acceptance = defaultdict(lambda: deque(maxlen=60))
    tape = {}
    for d, bars in data.items():
        pos = index.get_loc(str(d))
        if previous is None or pos != previous[0] + 1 or quarter(d) != previous[1]:
            volumes.clear()
            prior_acceptance.clear()
        previous = (pos, quarter(d))
        first, options = decide(bars, volumes)
        if not options:
            raise ValueError("Short session without an eligible time")
        ohlc = tuple(x[:4] for x in bars)
        old = setup(ohlc, "recovery")
        control = Trigger(90, old.width, None) if old else None
        qualified = [first] if first and first.relative is not None and first.relative >= 1.25 else []
        bounds = tuple(
            upside(bars, triggers, mode, delay)
            for delay in (0, 1)
            for triggers, mode in ((options, "single"), (options, "adaptive"),
                                   (qualified, "adaptive"))
        )
        rate = 0.
        if first and first.relative is not None:
            # Prior completed signals in this time slot, smoothed by a Beta(1,1) prior.
            outcomes = prior_acceptance[first.slot]
            rate = (1 + sum(outcomes)) / (2 + len(outcomes))
            outcomes.append(first.relative >= 1.25)
        tape[d] = Session(price_ticket(ohlc, first), price_ticket(ohlc, control),
                          price_ticket(ohlc, options[0]), bounds, rate)
        for item in options:
            volumes[item.slot].append(sum(x[4] for x in bars[item.slot-6:item.slot-1]))
    return tape
