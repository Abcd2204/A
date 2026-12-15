"""Offline QuantFlow research runner."""

import argparse
from pathlib import Path

import pandas as pd

from . import Run, VERDICT
from .pipeline import dataset, backtest, split, final, study, data_hash
from .registry import root, history, dump, digest, code_hash, trial, get
from .statistics import scenarios, returns


def execute(a, c, df):
    cmd = a.command
    if cmd == "backtest" and df.attrs["source"] == "synthetic":
        return backtest(c, df)
    if cmd in ("freeze", "holdout"):
        return final(c, df, cmd == "holdout")
    dev, start, _ = split(df)
    if cmd in ("compare", "robust"):
        return study(c, df, robust=cmd == "robust")
    if cmd == "train":
        from models import evaluate

        return evaluate(
            dev, a.model, a.objective, cost_bps=c.cost_bps, artifact_dir=root() / "models"
        )
    if cmd == "pairs":
        from strategies import pairs

        return pairs(dev, *a.pair)
    report = backtest(c, dev, start, "validation")
    if cmd == "prop":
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
            rules=Rules.load(a.rules),
            historical_oos=df.attrs["source"] == "alpaca-iex",
        )
    return report


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument(
        "command",
        choices=[
            "backtest",
            "train",
            "robust",
            "compare",
            "pairs",
            "prop",
            "scenarios",
            "history",
            "freeze",
            "holdout",
            "report",
        ],
    )
    parser.add_argument("--config", type=Path, default=Path("config/default.json"))
    parser.add_argument("--data", type=Path, help="Checksummed Parquet. Default is synthetic.")
    parser.add_argument("--rules", type=Path, default=Path("config/prop/hypothetical-v1.json"))
    parser.add_argument("--model", default="ridge")
    parser.add_argument("--objective", default="net")
    parser.add_argument("--pair", nargs=2, default=["SPY", "QQQ"])
    parser.add_argument("--id")
    a = parser.parse_args()
    if a.command in ("scenarios", "history", "report"):
        print(
            dump(
                scenarios()
                if a.command == "scenarios"
                else history()
                if a.command == "history"
                else get(a.id)
            )
        )
        return
    c = Run.model_validate_json(a.config.read_bytes())
    df = dataset(c, a.data)
    if a.command in ("train", "pairs", "prop", "compare", "robust"):
        cfg = dict(
            command=a.command,
            run=c.model_dump(mode="json"),
            model=a.model,
            objective=a.objective,
            pair=a.pair,
            rules=digest(a.rules.read_bytes()) if a.command == "prop" else None,
        )
        fp = digest(dump([cfg, code_hash(), data_hash(df)]).encode())
        out = trial(
            "analysis/" + df.attrs["source"],
            cfg,
            fp,
            lambda: {"result": execute(a, c, df), "verdict": VERDICT},
        )
    else:
        out = execute(a, c, df)
    if "id" in out:
        report = root() / (a.command + "-" + out["id"] + ".json")
        report.write_text(dump(out), encoding="utf-8")
        print("Report", report)
    print(dump({k: v for k, v in out.items() if k not in ("orders", "trades", "daily", "monthly")}))


if __name__ == "__main__":
    main()
