"""Translate actual fills and exposures into prop simulation events."""

import pandas as pd
from .statistics import returns


def programme(report, rules=None):
    from prop import compare, Rules

    r = returns(report)
    dates = pd.to_datetime([order["date"] for order in report["orders"]])
    events = pd.DataFrame(
        {
            "orders": dates.value_counts().reindex(r.index, fill_value=0),
            "traded": r.index.isin(pd.to_datetime([t["date"] for t in report["trades"]])),
            "overnight": [d["exposure"] > 0 or d["pending"] > 0 for d in report["daily"][1:]],
        },
        index=r.index,
    )
    return compare(
        r,
        events=events,
        rules=Rules.load(rules) if rules else Rules.load(),
        historical_oos=report["source"] == "alpaca-iex",
    )
