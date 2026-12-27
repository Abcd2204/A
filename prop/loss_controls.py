"""Failure-exit comparison on the original first-breakout tickets."""
from dataclasses import dataclass, replace

from prop.breakout import prepare
from prop.micro_proxy import FailureExit, Idea, path
from prop.vwap_replay import Policy, replay


@dataclass(frozen=True)
class Variant:
    closes: int = 0
    risk_scale: float = 1.
    policy: Policy = Policy()


CORE = {
    "baseline": Variant(),
    "exit": Variant(closes=2),
    "half": Variant(risk_scale=.5),
    "combined": Variant(closes=2, risk_scale=.5),
}


def variants():
    plans = dict(CORE)
    for name, setting in CORE.items():
        for suffix, p in {
            "double": Policy(cost=2), "delay": Policy(delay=1),
            "both": Policy(delay=1, cost=2), "impact": Policy(impact=True),
            "no_events": Policy(skip_events=True),
        }.items():
            plans[name + "_" + suffix] = replace(setting, policy=p)
    plans.update(
        cash=Variant(policy=Policy(signal="cash")),
        unverified=Variant(closes=2, policy=Policy(mode="funded")),
        one_close=Variant(closes=1), three_closes=Variant(closes=3),
        single=Variant(policy=Policy(mode="single")),
        single_exit=Variant(closes=2, policy=Policy(mode="single")),
    )
    return plans


def reprice(candidate, prices, closes):
    """Change only the optional exit, leaving the trigger and hard stop unchanged."""
    ticket = candidate.reclaim
    if not ticket:
        return candidate, {}
    fills, info = {}, {}
    for (cost, delay), (entry, original) in ticket.fills.items():
        first = ticket.trigger.slot + delay
        if entry != prices[first][0]:
            raise ValueError("Entry changed")
        rule = FailureExit(candidate.evidence.prior_high, closes, delay) if closes else None
        idea = Idea(entry, prices[first:-1], prices[-1][0], ticket.trigger.width)
        audit = {}
        result = path(idea, cost, failure=rule, audit=audit)
        if not closes and result != original:
            raise ValueError("Original path mismatch")
        fills[cost, delay] = (entry, result)
        if (cost, delay) == (1, 0):
            info = {**audit, "first": first}
    return replace(candidate, reclaim=replace(ticket, fills=fills)), info


def prepare_variants(data):
    source = prepare(data)
    book, diagnostics = {}, {}
    for day, bars in data.items():
        prices = tuple(x[:4] for x in bars)
        book[day], diagnostics[day] = {}, {}
        for n in (0, 1, 2, 3):
            session, info = reprice(source[day][5], prices, n)
            book[day][n] = session
            diagnostics[day][n] = info
    return book, diagnostics


def account(days, tapes, spec, *, events=frozenset(), sample=None, trace=None):
    return replay(days, tapes[spec.closes], spec.policy, events, sample=sample, trace=trace,
                  risk_scale=spec.risk_scale)
