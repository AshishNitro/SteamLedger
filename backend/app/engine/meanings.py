"""What a tag can mean, and the unit and physical limits for each meaning.

To support a new measurement, add one entry here. Import, mapping, quality
checks, and the API pick it up from this list.
"""

from dataclasses import dataclass
from typing import Literal

Group = Literal["flow", "steam", "column", "quality"]
Source = Literal["historian", "lab"]

MASS_FLOW = ("t/h", "kg/h", "kg/min", "kg/s", "lb/h", "klb/h")
TEMPERATURE = ("degC", "degF", "K")
PRESSURE = ("bar", "bar(g)", "mbar", "kPa", "kPa(g)", "MPa", "psi", "psi(g)", "mmHg")
PRESSURE_DROP = ("mbar", "bar", "kPa", "psi", "mmHg", "inH2O")
COMPOSITION = ("wt%", "kg/kg", "ppm(w)")


@dataclass(frozen=True)
class Meaning:
    id: str
    label: str
    group: Group
    source: Source
    required: bool
    unit: str
    units: tuple[str, ...]
    low: float
    high: float
    help: str


MEANINGS: dict[str, Meaning] = {
    m.id: m
    for m in (
        Meaning(
            "feed_flow",
            "Feed flow",
            "flow",
            "historian",
            True,
            "t/h",
            MASS_FLOW,
            0,
            2000,
            "Mass flow into the column.",
        ),
        Meaning(
            "distillate_flow",
            "Distillate flow",
            "flow",
            "historian",
            True,
            "t/h",
            MASS_FLOW,
            0,
            2000,
            "Top product that leaves the system. Do not use reflux here.",
        ),
        Meaning(
            "bottoms_flow",
            "Bottoms flow",
            "flow",
            "historian",
            True,
            "t/h",
            MASS_FLOW,
            0,
            2000,
            "Liquid that leaves the bottom of the column.",
        ),
        Meaning(
            "reflux_flow",
            "Reflux flow",
            "flow",
            "historian",
            False,
            "t/h",
            MASS_FLOW,
            0,
            5000,
            "Condensed top product that returns to the column. Used as evidence only.",
        ),
        Meaning(
            "steam_flow",
            "Reboiler steam flow",
            "steam",
            "historian",
            True,
            "t/h",
            MASS_FLOW,
            0,
            1000,
            "Steam mass flow to the reboiler.",
        ),
        Meaning(
            "steam_pressure",
            "Steam pressure",
            "steam",
            "historian",
            False,
            "bar",
            PRESSURE,
            0.05,
            150,
            "Needed for reboiler duty.",
        ),
        Meaning(
            "steam_temperature",
            "Steam temperature",
            "steam",
            "historian",
            False,
            "degC",
            TEMPERATURE,
            20,
            600,
            "Needed for reboiler duty.",
        ),
        Meaning(
            "condensate_temperature",
            "Condensate temperature",
            "steam",
            "historian",
            False,
            "degC",
            TEMPERATURE,
            0,
            350,
            "Needed for reboiler duty. Also helps to check steam traps.",
        ),
        Meaning(
            "column_pressure",
            "Column pressure",
            "column",
            "historian",
            True,
            "bar",
            PRESSURE,
            0.001,
            100,
            "Pressure at the top of the column.",
        ),
        Meaning(
            "column_dp",
            "Column pressure drop",
            "column",
            "historian",
            False,
            "mbar",
            PRESSURE_DROP,
            0,
            2000,
            "Bottom pressure minus top pressure. A fast rise can indicate flooding.",
        ),
        Meaning(
            "top_temperature",
            "Top temperature",
            "column",
            "historian",
            True,
            "degC",
            TEMPERATURE,
            -100,
            400,
            "Temperature at the top of the column.",
        ),
        Meaning(
            "bottom_temperature",
            "Bottom temperature",
            "column",
            "historian",
            True,
            "degC",
            TEMPERATURE,
            -100,
            500,
            "Temperature at the bottom of the column.",
        ),
        Meaning(
            "feed_temperature",
            "Feed temperature",
            "column",
            "historian",
            False,
            "degC",
            TEMPERATURE,
            -50,
            400,
            "Used as evidence. A colder feed needs more steam.",
        ),
        Meaning(
            "distillate_purity",
            "Distillate purity",
            "quality",
            "lab",
            True,
            "wt%",
            COMPOSITION,
            0,
            100,
            "Laboratory result with its sample time.",
        ),
        Meaning(
            "feed_composition",
            "Feed composition",
            "quality",
            "lab",
            False,
            "wt%",
            COMPOSITION,
            0,
            100,
            "Light component in the feed. Without it, the expected range is wider.",
        ),
    )
}

REQUIRED: tuple[str, ...] = tuple(m.id for m in MEANINGS.values() if m.required)
