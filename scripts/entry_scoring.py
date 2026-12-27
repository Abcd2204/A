"""Out-of-time scoring and trade attribution. Diagnostics do not feed orders."""
import numpy as np
from sklearn.metrics import roc_auc_score

from prop.entry_meta import COLUMNS
from prop.mnq_risk import size
from scripts.breakout_diagnostics import clock


def scoring(days, book, decisions):
    active = [d for d in days if decisions[d].scores]
    if not active:
        return {"predictions": 0}
    realized = np.array([book[d].reclaim.fills[1, 0][1].net for d in active])
    won = realized > 0
    risk = np.array([2 * book[d].evidence.trigger.width + 4 for d in active])
    result = {"predictions": len(active), "eligible": int((risk <= 125).sum()),
              "observed_win_rate": round(float(won.mean()), 6)}
    for key in COLUMNS:
        selected = [decisions[d].scores[key] for d in active]
        p = np.array([f.probability for f in selected])
        forecasts = np.array([f.expected_r for f in selected])
        accept = np.array([f.accept for f in selected])
        result[key] = {
            "mean_p": round(float(p.mean()), 6),
            "brier": round(float(((p - won)**2).mean()), 6),
            "auc": round(float(roc_auc_score(won, p)), 6) if 0 < won.sum() < len(won) else None,
            "mae_r": round(float(np.abs(forecasts - realized / risk).mean()), 6),
            "accepted": int(accept.sum()),
            "eligible_accepted": int((accept & (risk <= 125)).sum()),
        }
    return result


def delta(original, alternative):
    """Attribute net change between independent account replays by trade date."""
    old, new = ({t["day"]: t["net"] for t in trades} for trades in (original, alternative))
    skipped = [old[d] for d in old.keys() - new.keys()]
    added = [new[d] for d in new.keys() - old.keys()]
    common = old.keys() & new.keys()
    return {
        "kept": len(common), "avoided": sum(n < 0 for n in skipped),
        "loss_saved": -sum(n for n in skipped if n < 0),
        "missed": sum(n > 0 for n in skipped), "gain_given_up": sum(n for n in skipped if n > 0),
        "skipped_flat": skipped.count(0.), "new": len(added), "new_net": sum(added),
        "common_sizing_delta": sum(new[d] - old[d] for d in common),
    }


def audit(days, book, decisions, trades, trace):
    old, new = ({t["day"]: t for t in trades[k]} for k in ("volume", "meta"))
    for day in days:
        s, d = book[day].evidence, decisions[day]
        score = d.scores.get("meta")
        status, budget = trace.get(day, ("terminated", 0.))
        if status != "terminated":
            if not s:
                status = "no_break"
            elif s.trigger.relative is None:
                status = "no_volume_history"
            elif not score:
                status = "training"
            elif not score.accept:
                status = "nonpositive" if score.expected_r <= 0 else "unstable"
        a, b = old.get(str(day), {}), new.get(str(day), {})
        if bool(b) != (status == "fill"):
            raise ValueError("Signal and ledger diverged")
        yield {
            "day": str(day), "time": clock(s.trigger.slot - 2) if s else None,
            "train_n": d.history_n, "train_through": d.last_train,
            "rvol": round(s.trigger.relative, 6) if s and s.trigger.relative is not None else None,
            "stop": s.trigger.width if s else None,
            "p_win": round(score.probability, 8) if score else None,
            "expected_r": round(score.expected_r, 8) if score else None,
            "votes": score.votes if score else None, "status": status,
            "budget": round(budget, 4),
            "max_qty": size(s.trigger.width, budget, mode="adaptive") if s else None,
            "old_qty": a.get("qty", 0), "old_net": a.get("net", 0.),
            "qty": b.get("qty", 0), "net": b.get("net", 0.),
            "one_lot_after": book[day].reclaim.fills[1, 0][1].net if score else None,
        }
