import numpy as np
import pandas as pd

from app.services.thinning import thin


def minutes(count: int) -> pd.DatetimeIndex:
    return pd.date_range("2026-06-01", periods=count, freq="5min", tz="UTC")


def test_a_single_high_reading_survives_in_fifty_thousand():
    values = np.full(50_000, 5.0)
    values[31_234] = 9.0
    points = thin(minutes(50_000), values, np.ones(50_000, bool), 1500, breaks=True)
    assert len(points) <= 1500
    assert (int(minutes(50_000)[31_234].timestamp() * 1000), 9.0) in points


def test_a_gap_breaks_the_line():
    times = minutes(100).delete(range(40, 60))
    points = thin(times, np.ones(80), np.ones(80, bool), 1500, breaks=True)
    nulls = [time for time, value in points if value is None]
    assert len(nulls) == 1
    assert times[39].timestamp() * 1000 < nulls[0] < times[40].timestamp() * 1000


def test_a_gap_still_breaks_the_line_after_thinning():
    times = minutes(20_000).delete(range(9_000, 9_010))
    count = len(times)
    points = thin(times, np.ones(count), np.ones(count, bool), 200, breaks=True)
    assert [value for _, value in points].count(None) == 1


def test_an_impossible_value_becomes_a_break_and_not_a_point():
    values = np.array([5.0, 5.0, 9999.0, 5.0, 5.0])
    points = thin(minutes(5), values, values < 100, 1500, breaks=True)
    assert [value for _, value in points] == [5.0, 5.0, None, 5.0, 5.0]


def test_no_usable_values_gives_no_points():
    assert thin(minutes(3), np.ones(3), np.zeros(3, bool), 1500, breaks=True) == []
