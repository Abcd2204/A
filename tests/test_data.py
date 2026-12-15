import pandas as pd
import pytest

from data import synthetic, validate


def test_fixture():
    df = synthetic(["QQQ", "SPY"], "2023-12-22", "2023-12-29")
    assert df.attrs["source"] == "synthetic"
    assert len(df) == 10
    pd.testing.assert_frame_equal(
        df.iloc[:6], synthetic(["SPY", "QQQ"], "2023-12-22", "2023-12-27")
    )
    for bad in (
        df.drop(3),
        pd.concat([df, df.tail(1)]),
        df.assign(date=df.date.dt.tz_localize("UTC")),
        df.assign(high=0.0),
        df.assign(volume=-1),
        df.assign(split=0.0),
        df.assign(date=df.date + pd.Timedelta(hours=1)),
        df.assign(close=float("nan")),
    ):
        with pytest.raises(ValueError):
            validate(bad)
