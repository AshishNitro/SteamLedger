"""Plant events, such as shutdowns.

One wrong row stops the file, because a lost shutdown looks like a steam problem.
"""

import re
from pathlib import Path
from typing import get_args

import pandas as pd

from app.engine.types import Event, EventType

from .columns import find_column, find_required, read_times
from .read import read_table
from .types import DateOrder, EventsImport, ImportProblem, ImportReport

REQUIRED = {
    "type": {"type", "event", "eventtype"},
    "start": {"start", "starttime", "begin"},
    "end": {"end", "endtime", "stop"},
}
GRADE = {"grade", "newgrade"}
DESCRIPTION = {"description", "comment", "remark", "reason"}


def parse_events(path: Path, tz: str, date_order: DateOrder = "auto") -> EventsImport:
    table = read_table(path)
    report = ImportReport(rows_read=len(table))
    column = find_required(table, REQUIRED, "An event file needs the columns type, start, and end.")
    grade, description = find_column(table, GRADE), find_column(table, DESCRIPTION)
    starts, ends = (
        _event_times(table[column[name]], name, tz, date_order, report) for name in ("start", "end")
    )

    events = [
        _event(
            row,
            table.at[row, column["type"]],
            starts[row],
            ends[row],
            table.at[row, grade] if grade else "",
            table.at[row, description] if description else "",
        )
        for row in table.index
    ]
    unique = list(dict.fromkeys(events))
    report.duplicate_rows = len(events) - len(unique)
    report.start, report.end = starts.min(), ends.max()
    return EventsImport(unique, report)


def _event_times(
    texts: pd.Series, name: str, tz: str, date_order: DateOrder, report: ImportReport
) -> pd.Series:
    # Events are not a regular series, so their order cannot separate the repeated autumn hour.
    each_row_alone = pd.Series(texts.index, index=texts.index)
    times = read_times(texts, tz, date_order, report, groups=each_row_alone)
    wrong = times.index[times.isna()]
    if len(wrong):
        raise ImportProblem(
            f"Row {wrong[0]} has no valid {name} time. Correct it. In the hour that repeats when daylight "
            "saving ends, add the offset, such as 2026-10-25T02:30+01:00."
        )
    return times


def _event(
    row: int, kind: str, start: pd.Timestamp, end: pd.Timestamp, grade: str, description: str
) -> Event:
    known = get_args(EventType)
    event_type = re.sub(r"[\s_-]+", "_", kind.lower())
    if event_type not in known:
        raise ImportProblem(f"Row {row} has the unknown event type '{kind}'. Use one of: {', '.join(known)}.")
    if end < start:
        raise ImportProblem(f"Row {row} ends before it starts.")
    if end == start:
        raise ImportProblem(
            f"Row {row} starts and ends at the same time. Enter the end, when operation was normal again."
        )
    if event_type == "grade_change" and not grade:
        raise ImportProblem(f"Row {row} is a grade change and needs the new grade in the grade column.")
    return Event(event_type, start, end, grade or None, description)
