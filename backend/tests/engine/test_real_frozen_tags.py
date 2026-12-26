"""A real data system that stopped: temperatures and pressure froze together, and the flows went on."""

from pathlib import Path

import pandas as pd

from app.engine.quality import check

TAGS = {
    "T101": "bottom_temperature",
    "T116": "top_temperature",
    "PIC101": "column_pressure",
    "M101": "feed_flow",
    "M103": "bottoms_flow",
}


def test_every_frozen_tag_is_stuck_and_the_moving_flows_are_not(make_plant):
    excerpt = pd.read_csv(Path(__file__).parent / "data" / "frozen_tags_excerpt.csv", comment="#")
    readings = excerpt.rename(columns=TAGS).assign(column_pressure=excerpt.PIC101 / 1000)
    readings.index = pd.date_range("2023-05-16 03:49:52", periods=len(readings), freq="30s", tz="UTC")
    checked = check(make_plant(days=1).input(readings=readings, kind="quality"))

    stuck = {i.meaning: (i.start, i.end, i.count) for i in checked.issues if i.kind == "stuck"}
    # The freeze starts at the 11th reading and lasts for 370 readings: 3 h and 5 min.
    freeze = (readings.index[10], readings.index[-1] + pd.Timedelta("30s"), 370)
    assert stuck == dict.fromkeys(["bottom_temperature", "top_temperature", "column_pressure"], freeze)
