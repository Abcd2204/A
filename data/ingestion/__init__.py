from datetime import datetime, timezone

from data.providers import DailyProvider
from data.storage import save_daily
from data.validation import check_symbols, outliers, sessions, validate


def ingest(provider: DailyProvider, symbols, start, end, output):
    check_symbols(symbols)
    if not len(sessions(start, end)):
        raise ValueError("No sessions")
    df = provider.daily(symbols, start, end)
    df = df.drop_duplicates().sort_values(["date", "symbol"], ignore_index=True)
    validate(df, start, end, symbols)
    df.attrs.update(
        start=str(start), end=str(end), retrieved=datetime.now(timezone.utc).isoformat()
    )
    flags = outliers(df)
    if len(flags):
        raise ValueError(f"Review moves exceeding 25% before publishing: {flags.head(10)}")
    return save_daily(df, output)
