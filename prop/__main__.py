"""Research-only CSV interface."""

import argparse
import json
from pathlib import Path

import pandas as pd

from .report import compare
from .rules import Rules


def main(argv=None):
    parser = argparse.ArgumentParser(description="Offline evaluation and payout simulation")
    parser.add_argument("--input", type=Path, required=True, help="CSV of net returns and events")
    parser.add_argument("--rules", type=Path, help="Versioned hypothetical JSON rules")
    parser.add_argument("--paths", type=int, default=500)
    parser.add_argument("--horizon", type=int, default=252)
    parser.add_argument("--block", type=int, default=10)
    parser.add_argument("--seed", type=int, default=42)
    parser.add_argument("--fx", type=float, default=7.8)
    parser.add_argument("--fx-bps", type=float, default=25)
    parser.add_argument(
        "--historical-oos",
        action="store_true",
        help="Declare authenticated historical out-of-sample input",
    )
    args = parser.parse_args(argv)
    try:
        rows = pd.read_csv(args.input)
        rows.index = pd.to_datetime(rows.pop("date"), format="%Y-%m-%d")
        returns = rows.pop("net_return")
        if "marks" in rows:
            rows["marks"] = rows["marks"].map(json.loads)
        unknown = set(rows) - {"orders", "traded", "overnight", "weekend", "news_trade", "marks"}
        if unknown:
            raise ValueError(f"Unknown event columns: {sorted(unknown)}")
        report = compare(
            returns,
            events=rows,
            rules=Rules.load(args.rules) if args.rules else None,
            paths=args.paths,
            horizon=args.horizon,
            block=args.block,
            seed=args.seed,
            fx=args.fx,
            fx_bps=args.fx_bps,
            historical_oos=args.historical_oos,
        )
        print(json.dumps(report, allow_nan=False, indent=2))
    except (KeyError, ValueError, OSError, TypeError) as error:
        parser.error(str(error))


if __name__ == "__main__":
    main()
