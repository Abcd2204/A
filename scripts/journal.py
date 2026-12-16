"""Copy trusted SQLite journals into a new directory. A restore always latches paper stop."""

import argparse
import sqlite3
from pathlib import Path

from execution import request_stop


def copy(source: Path, destination: Path, restore: bool):
    files = [p for p in (source / "paper.sqlite", source / "research.sqlite") if p.is_file()]
    if not files:
        raise ValueError("No journals found")
    destination.mkdir(mode=0o700, parents=True, exist_ok=False)
    for path in files:
        src = sqlite3.connect(path.resolve().as_uri() + "?mode=ro", uri=True)
        dst = sqlite3.connect(destination / path.name)
        try:
            src.backup(dst)
            if dst.execute("PRAGMA integrity_check").fetchall() != [("ok",)]:
                raise ValueError("Integrity check failed. Discard the incomplete copy.")
        finally:
            src.close()
            dst.close()
    if restore and (destination / "paper.sqlite").exists():
        request_stop(destination / "paper.sqlite")


def main():
    cli = argparse.ArgumentParser(description=__doc__)
    cli.add_argument("action", choices=["backup", "restore"])
    cli.add_argument("source", type=Path)
    cli.add_argument("destination", type=Path)
    args = cli.parse_args()
    copy(args.source, args.destination, args.action == "restore")


if __name__ == "__main__":
    main()
