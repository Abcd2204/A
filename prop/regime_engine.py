"""Chronological intraday policy comparisons. No live execution adapters."""
from collections import Counter
from dataclasses import dataclass
from datetime import date

from prop.cycles import Account, IDLE, Scenario
from prop.micro_proxy import Idea, POINT, allowed, path, setup
from prop.regime_models import fit_models, garch_sigma, signal, slots
from prop.regime_risk import Reserve, reserve


@dataclass(frozen=True)
class Policy:
    family: str = "both"
    markov: bool = False
    ridge: bool = False
    garch: bool = False
    uncertainty: bool = False
    simulation: bool = False


POLICIES = {
    "cash": Policy("cash"),
    "recovery": Policy("recovery"),
    "trend": Policy("trend"),
    "reversal": Policy("reversal"),
    "router": Policy(),
    "markov": Policy(markov=True),
    "ridge": Policy(ridge=True),
    "garch": Policy(garch=True),
    "markov_ridge": Policy(markov=True, ridge=True),
    "markov_garch": Policy(markov=True, garch=True),
    "combined": Policy(markov=True, ridge=True, garch=True),
    "full": Policy(markov=True, ridge=True, garch=True, uncertainty=True, simulation=True),
}
STRESS = {"base": (1, 0), "double": (2, 0), "late": (1, 1)}
RULES = Scenario()


@dataclass(frozen=True)
class Opportunity:
    slot: int
    family: str
    edge: float
    expected: float
    lower: float
    sigma: float
    fills: dict


@dataclass(frozen=True)
class Session:
    options: tuple
    stress: Reserve


def order(bars, s, delay):
    i = s.slot + delay
    return Idea(bars[i][0], tuple(bars[i:-1]), bars[-1][0], s.width)


def candidates(bars):
    for slot in slots(bars):
        s = signal(bars[:slot-1], slot)
        if s.family != "cash":
            yield s


def training_day(bars):
    """Retain skipped labels. The risk reference takes the first affordable order."""
    labels = []
    reference = IDLE
    submitted = False
    for s in candidates(bars):
        idea = order(bars, s, 0)
        labels.append((s, path(idea).net))
        if not submitted and s.width * POINT + 8 <= 125:
            submitted = True
            if allowed(idea, RULES.balance, 125, 2):
                reference = path(idea, 2)
    return labels, reference


def opportunity(bars, models, s):
    # The decision reads no bar at or after the skipped minute.
    probs = models.markov[s.state]
    mean, lower = models.score(s)
    sigma = garch_sigma(bars[:s.slot-1], models.variance)
    # Cache what would happen after each decision. Selection never reads future returns.
    fills = {}
    for name, (cost, delay) in STRESS.items():
        idea = order(bars, s, delay)
        fills[name] = (idea, path(idea, cost))
    return Opportunity(s.slot, s.family, float(probs[2] - probs[0]), mean, lower, sigma, fills)


def prepare_day(bars, models, stress):
    choices = [opportunity(bars, models, s) for s in candidates(bars)]
    if setup(bars, "recovery") is not None:
        fills = {}
        for name, (cost, delay) in STRESS.items():
            idea = setup(bars, "recovery", delay)
            fills[name] = (idea, path(idea, cost))
        choices.append(Opportunity(90, "recovery", 0, 0, 0, 0, fills))
    return Session(tuple(sorted(choices, key=lambda x: x.slot)), stress)


def fit_dates(dates, month):
    # All labels are flat within one day. Embargo the last prior complete session too.
    return [d for d in sorted(dates) if d < month][:-1]


def walk_forward(data, requested):
    if any(d.year == 2024 for d in data) or not set(requested).issubset(data):
        raise ValueError("Holdout or missing session")
    if list(requested) != sorted(set(requested)):
        raise ValueError("Expected unique chronological evaluation sessions")
    books, fits, labels, reference = {}, {}, {}, {}
    previous = None
    for day in requested:
        month = date(day.year, day.month, 1)
        if month != previous:
            train = fit_dates(data, month)
            for d in train:
                if d not in labels:
                    labels[d], reference[d] = training_day(data[d])
            models = fit_models(data, labels, train)
            stress = reserve(train, [reference[d] for d in train], RULES.drawdown)
            fits[str(month)] = {
                "last_train": str(train[-1]), "sessions": len(train),
                "setups": models.observations, "transition": models.markov.round(5).tolist(),
                "minute_variance_bp2": round(models.variance, 6),
                "scaled_coefficients": models.ridge.coef_.round(5).tolist(),
            }
            previous = month
        books[day] = prepare_day(data[day], models, stress)
    return books, fits


def reason(option, policy, budget, cost, loss, stress):
    if policy.family == "cash" or budget <= 0:
        return "cash"
    if policy.family == "both":
        if option.family not in ("trend", "reversal"):
            return "other"
    elif option.family != policy.family:
        return "other"
    if policy.markov and option.edge <= 0:
        return "markov"
    if policy.ridge and option.expected <= 0:
        return "ridge"
    if policy.garch and option.sigma > budget:
        return "garch"
    if policy.uncertainty and option.lower <= 0:
        return "uncertain"
    idea = option.fills["base"][0]
    planned = idea.width * POINT + 4 * cost
    if planned > budget:
        return "budget"
    if policy.simulation and stress.failure_rate(loss, planned, RULES.drawdown) > 0.05:
        return "stress"
    return "submit"


def choose(session, policy, account, day, trial, counts=None):
    # First qualifying order only. An unfilled order consumes the session's attempt.
    cost = STRESS[trial][0]
    budget = account.budget(day)
    loss = account.peak - account.equity
    for option in session.options:
        why = reason(option, policy, budget, cost, loss, session.stress)
        if counts is not None:
            counts[why] += 1
        if why != "submit":
            continue
        idea, outcome = option.fills[trial]
        if not allowed(idea, account.equity, budget, cost):
            if counts is not None:
                counts["no_fill"] += 1
            return IDLE
        if counts is not None:
            counts["filled_" + option.family] += 1
        return outcome
    return IDLE


def replay(days, tape, policy, trial="base", sample=None):
    account = Account(RULES)
    counts = Counter() if sample is None else None
    for day, index in zip(days, range(len(days)) if sample is None else sample, strict=True):
        outcome = choose(tape[index], policy, account, day, trial, counts)
        account.settle(day, outcome)
        if account.breached:
            break
    if sample is not None:
        return (account.equity - RULES.balance, account.worst, account.wins, account.breached,
                not account.breached and account.peak - account.equity >= .9 * RULES.drawdown)
    return {**account.report(), "block_pnl": account.completed, "decisions": dict(counts)}
