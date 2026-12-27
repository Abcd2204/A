"""Build the offline signal viewer from the tracked audit. Python standard library only."""
import csv
import json
from pathlib import Path


def build(source=Path("experiments/breakout-v1.csv"), destination=Path("var/signals.html")):
    with source.open(encoding="utf-8", newline="") as stream:
        rows = list(csv.DictReader(stream))
    if not rows or not any(row["status"] == "fill" for row in rows):
        raise ValueError("Expected a historical decision ledger with fills")
    html = Path(__file__).with_name("signal_viewer.html").read_text(encoding="utf-8")
    safe = json.dumps(rows, separators=(",", ":")).replace("<", r"\u003c")
    destination.parent.mkdir(parents=True, exist_ok=True)
    destination.write_text(html.replace("__DECISIONS__", safe), encoding="utf-8")
    return destination


if __name__ == "__main__":
    print(build().resolve().as_uri())
