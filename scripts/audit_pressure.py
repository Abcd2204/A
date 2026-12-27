"""Second calculation of the six-slot bounds. Shares only the validated input panel."""
from itertools import batched

import numpy as np


def net_envelope(bars, *, slots=None):
    """Enumerate each legal quantity, with no account history or margin constraint."""
    a = np.asarray(bars, dtype=float)
    result = {"base": 0., "double": 0., "late": 0., "both": 0., "single": 0.}
    if slots is None:
        slots = range(30, 331, 60)
    for first in slots:
        if first >= len(a) - 1:
            break
        observed = a[first - 30:first - 1]
        span = observed[:, 1].max() - observed[:, 2].min()
        stop_distance = max(10., np.floor(span * 2.) / 4.)
        for extra in (0, 1):
            held = a[first + extra:-1]
            entry = held[0, 0]
            # Stop in force at the START of each bar. First 15 use only the initial stop.
            stops = np.full(len(held), entry - stop_distance)
            if len(held) > 15:
                lows = np.lib.stride_tricks.sliding_window_view(held[:-1, 2], 15).min(axis=1)
                eligible = held[14:-1, 3] >= entry + 2 * stop_distance
                stops[15:] = np.maximum(stops[15:], np.where(eligible, lows, -np.inf))
                stops = np.maximum.accumulate(stops)
            hits = np.flatnonzero(held[:, 2] <= stops)
            exit_price = a[-1, 0]
            if hits.size:
                i = hits[0]
                exit_price = min(held[i, 0], stops[i])
            for cost, label in zip((4, 8), (("base", "double"), ("late", "both"))[extra],
                                   strict=True):
                for units in range(1, 6):
                    if units * (2 * stop_distance + cost) > 125:
                        break
                    value = float(units * (2 * (exit_price - entry) - cost))
                    result[label] = max(result[label], value)
                    if label == "base" and units == 1:
                        result["single"] = max(result["single"], value)
    return result


def audit_limits(data, periods):
    """Rebuild cohorts by calendar rather than relying on the study window iterator."""
    checked = 0
    for key, report in periods.items():
        year, month = map(int, key.split("-"))
        eligible = [day for day in data if day.year == year and month <= day.month < month + 6]
        targets = report["ceilings"]
        windows = [days for days in batched(eligible, 10) if len(days) == 10]
        if len(windows) != len(targets["base"]["net_or_gross"]):
            raise ValueError("Inconsistent number of windows")
        for index, days in enumerate(windows):
            values = [net_envelope(data[d]) for d in days]
            for field in values[0]:
                amount = sum(v[field] for v in values)
                if amount != targets[field]["net_or_gross"][index]:
                    raise ValueError((key, index, field, amount))
                checked += 1
    return checked
