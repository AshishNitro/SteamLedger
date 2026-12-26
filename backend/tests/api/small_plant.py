"""A small plant file set with one obvious steam problem, so API tests stay fast."""

from dataclasses import dataclass
from pathlib import Path

import numpy as np
import pandas as pd

HISTORIAN_TAGS = {
    "FI-101": ("feed_flow", "kg/h"),
    "FI-102": ("distillate_flow", "kg/h"),
    "FI-103": ("bottoms_flow", "kg/h"),
    "FI-201": ("steam_flow", "kg/h"),
    "PI-101": ("column_pressure", "bar"),
    "TI-101": ("top_temperature", "degC"),
    "TI-102": ("bottom_temperature", "degC"),
    "TI-103": ("feed_temperature", "degC"),
}
LAB_TESTS = {"MEOH-D": ("distillate_purity", "wt%"), "MEOH-F": ("feed_composition", "wt%")}
PROBLEM = (pd.Timestamp("2026-06-20", tz="UTC"), pd.Timestamp("2026-06-22", tz="UTC"))
SHUTDOWN = (pd.Timestamp("2026-06-12 08:00", tz="UTC"), pd.Timestamp("2026-06-12 20:00", tz="UTC"))
READINGS_PER_TAG = 24 * 96


@dataclass(frozen=True)
class SmallPlant:
    historian: Path
    lab: Path
    events: Path
    tag_list: Path


def write_small_plant(folder: Path) -> SmallPlant:
    noise = np.random.default_rng(7)
    index = pd.date_range("2026-06-01", periods=READINGS_PER_TAG, freq="15min", tz="UTC")
    size = len(index)
    in_problem = (index >= PROBLEM[0]) & (index < PROBLEM[1])
    readings = pd.DataFrame(
        {
            "FI-101": 10000 + noise.normal(0, 25, size),
            "FI-102": 4000 + noise.normal(0, 10, size),
            "FI-103": 6000 + noise.normal(0, 15, size),
            "FI-201": 4600 * np.where(in_problem, 1.12, 1) + noise.normal(0, 20, size),
            "PI-101": 1.1 + noise.normal(0, 0.002, size),
            "TI-101": 66 + noise.normal(0, 0.05, size),
            "TI-102": 102 + noise.normal(0, 0.05, size),
            "TI-103": 65 + noise.normal(0, 0.2, size),
        }
    )
    readings.insert(0, "Time", index.strftime("%Y-%m-%d %H:%M:%S%z"))
    plant = SmallPlant(*(folder / name for name in ("historian.csv", "lab.csv", "events.csv", "tags.csv")))
    readings.round(4).to_csv(plant.historian, index=False)

    samples = index[index.hour % 4 == 1][::4]
    lab = pd.concat(
        pd.DataFrame({"sample_time": samples, "test": test, "value": value, "unit": "wt%"})
        for test, value in (("MEOH-D", 99.7), ("MEOH-F", 40.0))
    )
    lab.insert(1, "result_time", lab["sample_time"] + pd.Timedelta("1h"))
    for column in ("sample_time", "result_time"):
        lab[column] = lab[column].dt.strftime("%Y-%m-%d %H:%M:%S%z")
    lab.to_csv(plant.lab, index=False)

    plant.events.write_text(
        f"start,end,type,description,grade\n{SHUTDOWN[0]},{SHUTDOWN[1]},shutdown,Pump <seal> repair,\n",
        encoding="utf-8",
    )
    plant.tag_list.write_text(
        "tag,description,unit\n"
        "FI-101,Feed flow,kg/h\nFI-201,Reboiler steam flow,kg/h\nPI-101,Column pressure,bar\n",
        encoding="utf-8",
    )
    return plant
