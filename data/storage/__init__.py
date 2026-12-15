"""Versioned local or mounted storage. Sidecars detect accidental mutation."""

import hashlib
import json
from pathlib import Path
import tempfile

import duckdb
import pandas as pd

from data.validation import validate


def digest(path):
    with Path(path).open("rb") as f:
        return hashlib.file_digest(f, "sha256").hexdigest()


def save_daily(df, path):
    validate(df)
    if df.attrs.get("source") not in {"csv", "alpaca-iex", "synthetic"}:
        raise ValueError("Source provenance required")
    path = Path(path)
    path.parent.mkdir(parents=True, exist_ok=True)
    with tempfile.TemporaryDirectory(dir=path.parent) as tmp:
        pq = Path(tmp) / "panel.parquet"
        df.to_parquet(pq, index=False, compression="zstd")
        manifest = {"version": 1, "sha256": digest(pq), "provenance": df.attrs, "rows": len(df)}
        meta = Path(tmp) / "manifest.json"
        meta.write_text(json.dumps(manifest, indent=2), encoding="utf8")
        pq.replace(path)
        meta.replace(path.with_suffix(path.suffix + ".json"))
    return manifest


def load_daily(path, *, raw_cache=False):
    path = Path(path)
    meta = json.loads(path.with_suffix(path.suffix + ".json").read_text(encoding="utf8"))
    if meta["version"] != 1 or digest(path) != meta["sha256"]:
        raise ValueError("Corrupt or unsupported dataset")
    df = pd.read_parquet(path)
    if df.attrs != meta["provenance"] or len(df) != meta["rows"]:
        raise ValueError("Dataset provenance mismatch")
    if df.attrs.get("source") not in {"synthetic", "alpaca-iex", "csv"}:
        raise ValueError("Unknown dataset origin")
    if (df.attrs.get("stage") == "raw-before-actions") != raw_cache:
        raise ValueError("Wrong stage of corporate action processing")
    validate(df)
    return df


def liquidity(path):
    """Descriptive statistics only. Never use full-sample totals to select trades."""
    df = load_daily(path)
    with duckdb.connect() as db:
        db.register("bars", df)
        return db.execute("""SELECT symbol,min(date) AS first_date,max(date) AS last_date,
            count(*) AS sessions,median(volume*close) AS median_dollar_volume,
            quantile_cont(volume*close,.1) AS p10_dollar_volume
            FROM bars GROUP BY symbol ORDER BY symbol""").df()
