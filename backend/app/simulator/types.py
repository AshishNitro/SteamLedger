"""Simulated plant data. Never present it as real, and never use it to claim savings."""

from dataclasses import dataclass

import pandas as pd

from app.engine.types import Event, Grade


@dataclass(frozen=True)
class PlantedProblem:
    kind: str  # excess_reflux, trap_leak, preheater_fouling, flooding, or weak_feed (no steam problem)
    start: pd.Timestamp
    end: pd.Timestamp
    steam_increase_pct: float  # true mean increase over the same operation without the problem
    hard: bool  # true increase below 3 %: the app should not raise an alert
    off_spec: bool  # purity is below the grade limit for most of the time


@dataclass(frozen=True)
class SimulatedColumn:
    """Settings that a user would type when they create this column."""

    name: str
    product: str
    timezone: str
    grades: tuple[Grade, ...]
    initial_grade: str
    lab_lag_minutes: int
    steam_cost_per_t: float
    currency: str


@dataclass(frozen=True)
class SimulatedPlant:
    column: SimulatedColumn
    readings: pd.DataFrame  # UTC index, one column per plant tag, in the plant's own units
    lab: pd.DataFrame  # columns: test, unit, sample_time (UTC), result_time (UTC), value
    events: tuple[Event, ...]
    tag_list: pd.DataFrame  # columns: tag, description, unit
    mapping: dict[str, tuple[str, str]]  # tag or lab test -> (meaning, unit)
    answer_key: tuple[PlantedProblem, ...]
