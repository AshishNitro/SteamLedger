"""Write the simulated plant as the files that a real plant would export."""

from pathlib import Path

import numpy as np
import pandas as pd

from .types import SimulatedPlant

LOCAL_TIME = "%Y-%m-%d %H:%M:%S"  # without an offset, so the last hour of summer time appears twice
FAULT_TEXTS = ("Bad", "I/O Timeout")
REPEATED_ROWS = 40  # a historian export often overlaps the previous one


def write_files(plant: SimulatedPlant, folder: Path) -> dict[str, Path]:
    tables = {
        "historian": _historian(plant),
        "lab": _laboratory(plant),
        "events": _events(plant),
        "tag_list": plant.tag_list,
    }
    paths = {}
    for kind, table in tables.items():
        paths[kind] = folder / f"{kind}.csv"
        table.to_csv(paths[kind], index=False)
    return paths


def _local(times: pd.Series | pd.DatetimeIndex, timezone: str) -> pd.Index:
    return pd.DatetimeIndex(times).tz_convert(timezone).strftime(LOCAL_TIME)


def _historian(plant: SimulatedPlant) -> pd.DataFrame:
    recorded = plant.readings.dropna(how="all")
    values = recorded.to_numpy()
    fault_text = np.resize(np.array(FAULT_TEXTS, dtype=object), values.shape)
    cells = np.where(np.isnan(values), fault_text, values.astype(object))
    table = pd.DataFrame(cells, columns=recorded.columns)
    table.insert(0, "timestamp", _local(recorded.index, plant.column.timezone))
    middle = len(table) // 2
    return pd.concat([table[: middle + REPEATED_ROWS], table[middle:]], ignore_index=True)


def _laboratory(plant: SimulatedPlant) -> pd.DataFrame:
    table = plant.lab[["sample_time", "result_time", "test", "value", "unit"]].copy()
    for column in ("sample_time", "result_time"):
        table[column] = _local(table[column], plant.column.timezone)
    return table


def _events(plant: SimulatedPlant) -> pd.DataFrame:
    zone = plant.column.timezone
    return pd.DataFrame(
        {
            "type": [event.type for event in plant.events],
            "start": _local([event.start for event in plant.events], zone),
            "end": _local([event.end for event in plant.events], zone),
            "grade": [event.grade for event in plant.events],
            "description": [event.description for event in plant.events],
        }
    )
