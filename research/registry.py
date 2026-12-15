"""Append one attempt per trial. Preserve failures and interruptions for review."""

import hashlib
import json
import os
import sqlite3
import uuid
import zlib
from contextlib import contextmanager
from pathlib import Path

import numpy as np
import pandas as pd


def root():
    path = Path(os.getenv("QF_HOME", "var"))
    path.mkdir(parents=True, exist_ok=True)
    return path


def code_hash():
    h = hashlib.sha256()
    for folder in [
        "data",
        "features",
        "strategies",
        "backtesting",
        "portfolio",
        "risk",
        "research",
        "models",
        "prop",
        "config",
    ]:
        for p in sorted(Path(folder).rglob("*")):
            if p.suffix in {".py", ".json"}:
                h.update(p.as_posix().encode())
                h.update(p.read_bytes())
    h.update(Path("uv.lock").read_bytes())
    return h.hexdigest()


def encode(x):
    if isinstance(x, np.generic):
        return x.item()
    if isinstance(x, pd.Timestamp):
        return x.isoformat()
    raise TypeError(type(x).__name__)


def dump(x):
    return json.dumps(x, default=encode, sort_keys=True, allow_nan=False)


def digest(data):
    return hashlib.sha256(data).hexdigest()


@contextmanager
def connect():
    db = sqlite3.connect(root() / "research.sqlite", timeout=10)
    try:
        with db:
            db.execute("""CREATE TABLE IF NOT EXISTS attempts(
                id TEXT PRIMARY KEY, started TEXT DEFAULT CURRENT_TIMESTAMP,
                fingerprint TEXT, source TEXT, config TEXT, status TEXT,
                summary TEXT, report BLOB, error TEXT)""")
            db.execute("""CREATE TABLE IF NOT EXISTS seals(
                dataset TEXT PRIMARY KEY, fingerprint TEXT, consumed INTEGER DEFAULT 0)""")
            yield db
    finally:
        db.close()


def history(demo_only=False):
    with connect() as db:
        rows = db.execute(
            """SELECT id,started,source,config,status,summary,error FROM attempts
            WHERE (?=0 OR source='synthetic') ORDER BY rowid DESC LIMIT 100""",
            (demo_only,),
        )
        return [
            dict(
                id=i,
                started=t,
                source=s,
                config=json.loads(c),
                status=status,
                metrics=json.loads(m or "{}"),
                error=e,
            )
            for i, t, s, c, status, m, e in rows
        ]


def get(run_id, demo_only=False):
    with connect() as db:
        row = db.execute(
            "SELECT report FROM attempts WHERE id=? AND status='complete' AND (?=0 OR source='synthetic')",
            (run_id, demo_only),
        ).fetchone()
        if row is None:
            raise KeyError(run_id)
        return json.loads(zlib.decompress(row[0]))


def trial(source, config, fingerprint, compute):
    """Do not persist exception strings, which may include credentials."""
    uid = uuid.uuid4().hex
    with connect() as db:
        cached = db.execute(
            "SELECT id FROM attempts WHERE fingerprint=? AND status='complete' ORDER BY rowid DESC LIMIT 1",
            (fingerprint,),
        ).fetchone()
        if cached:
            return get(cached[0])
        db.execute(
            "INSERT INTO attempts(id,fingerprint,source,config,status) VALUES(?,?,?,?,'started')",
            (uid, fingerprint, source, dump(config)),
        )
    try:
        out = (
            dict(id=uid, source=source, config=config, fingerprint=fingerprint, status="complete")
            | compute()
        )
        raw = dump(out)
        with connect() as db:
            db.execute(
                "UPDATE attempts SET status='complete',summary=?,report=? WHERE id=?",
                (dump(out.get("metrics", {})), zlib.compress(raw.encode()), uid),
            )
        return json.loads(raw)
    except Exception as exc:
        with connect() as db:
            db.execute(
                "UPDATE attempts SET status='failed',error=? WHERE id=?", (type(exc).__name__, uid)
            )
        raise


def seal(dataset, fingerprint, consume=False):
    with connect() as db:
        if not consume:
            try:
                db.execute(
                    "INSERT INTO seals(dataset,fingerprint) VALUES(?,?)", (dataset, fingerprint)
                )
            except sqlite3.IntegrityError:
                raise ValueError("Dataset already frozen") from None
        elif not db.execute(
            "UPDATE seals SET consumed=1 WHERE dataset=? AND fingerprint=? AND consumed=0",
            (dataset, fingerprint),
        ).rowcount:
            raise ValueError("Missing, changed or consumed freeze")


def reserve_dates(start, first_holdout, end):
    """One protected time boundary across all historical providers and symbol subsets.

    Register before development. Later runs may share the same split or use strictly
    disjoint histories. A different partition must never expose protected observations.
    """
    a, b, c = (v.date().isoformat() for v in (start, first_holdout, end))
    with connect() as db:
        db.execute("BEGIN IMMEDIATE")
        db.execute("""CREATE TABLE IF NOT EXISTS partitions(
            start TEXT, holdout TEXT, end TEXT, PRIMARY KEY(start,holdout,end))""")
        if db.execute(
            """SELECT 1 FROM partitions WHERE
            NOT (end < ? OR start > ?) AND (holdout<>? OR end<>?)""",
            (a, c, b, c),
        ).fetchone():
            raise ValueError("Overlapping historical research requires the same holdout dates")
        db.execute("INSERT OR IGNORE INTO partitions VALUES (?,?,?)", (a, b, c))


def trial_count():
    with connect() as db:
        return db.execute(
            "SELECT count(*) FROM attempts WHERE source NOT LIKE '%synthetic'"
        ).fetchone()[0]
