"""Results of reading a plant file. The importer never touches the database."""

from dataclasses import dataclass, field
from typing import Literal

import pandas as pd

from app.engine.types import Event

DateOrder = Literal["auto", "day_first", "month_first"]


class ImportProblem(Exception):
    """The file cannot be imported. The message goes to the user, so it says how to fix the file."""


@dataclass
class ImportReport:
    rows_read: int = 0
    duplicate_rows: int = 0
    not_numeric: int = 0
    rejected_times: int = 0
    interval_seconds: float | None = None
    start: pd.Timestamp | None = None
    end: pd.Timestamp | None = None
    tags: list[str] = field(default_factory=list)
    notes: list[str] = field(default_factory=list)


@dataclass
class HistorianImport:
    # Columns: tag (str), ts (UTC), value (float, never NaN). Unique per tag and ts.
    readings: pd.DataFrame
    report: ImportReport


@dataclass
class LabImport:
    # Columns: test (str), unit (str), sample_time (UTC), result_time (UTC or NaT), value.
    results: pd.DataFrame
    report: ImportReport


@dataclass
class EventsImport:
    events: list[Event]
    report: ImportReport


@dataclass(frozen=True)
class TagListRow:
    name: str
    description: str
    unit: str


@dataclass
class TagListImport:
    rows: list[TagListRow]
    report: ImportReport


@dataclass(frozen=True)
class Suggestion:
    meaning: str
    unit: str | None  # one of the meaning's units, or None when the file's unit is unknown
    reason: str
