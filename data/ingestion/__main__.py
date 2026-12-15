"""Validate daily historical data or generate a labelled fixture."""

import argparse
import json
from pathlib import Path

from data import synthetic
from data.ingestion import ingest
from data.providers import LocalCSV
from data.providers.alpaca import History
from data.storage import save_daily


def main():
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("--source", choices=["synthetic", "csv", "alpaca"], default="synthetic")
    p.add_argument("--start", required=True)
    p.add_argument("--end", required=True)
    p.add_argument("--symbols", nargs="+", required=True)
    p.add_argument("--output", type=Path, default=Path("var/bars.parquet"))
    p.add_argument("--input", type=Path)
    p.add_argument("--cache", type=Path, default=Path("var/cache"))
    p.add_argument("--actions", type=Path)
    p.add_argument("--seed", type=int, default=42)
    a = p.parse_args()
    if a.output.suffix != ".parquet" or a.output in [a.input, a.actions]:
        p.error("Choose a separate .parquet output")
    if (a.source == "csv") != (a.input is not None):
        p.error("--input is required and only supported for CSV")
    if a.actions and a.source != "alpaca":
        p.error("--actions is only supported for Alpaca")
    if a.source == "synthetic":
        result = save_daily(synthetic(a.symbols, a.start, a.end, a.seed), a.output)
    else:
        provider = LocalCSV(a.input) if a.source == "csv" else History(a.cache, a.actions)
        result = ingest(provider, a.symbols, a.start, a.end, a.output)
    print(json.dumps(result))


if __name__ == "__main__":
    main()
