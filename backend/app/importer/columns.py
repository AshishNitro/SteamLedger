"""Find columns by their usual names, and read their times."""

import re

import pandas as pd

from .timestamps import to_utc
from .types import DateOrder, ImportProblem, ImportReport

HEADER_OFFSET = re.compile(
    r"(?<![a-z])(?:UTC|GMT)(?![a-z])(?:\s*([+-])(\d{1,2})(?::?(\d{2}))?)?", re.IGNORECASE
)


def find_column(table: pd.DataFrame, names: set[str]) -> str | None:
    matches = [column for column in table.columns if _plain(column) in names]
    if len(matches) > 1:
        raise ImportProblem(
            f"The columns {' and '.join(matches)} have the same purpose. Keep only one of them."
        )
    return matches[0] if matches else None


def find_required(table: pd.DataFrame, wanted: dict[str, set[str]], hint: str) -> dict[str, str]:
    found = {purpose: find_column(table, names) for purpose, names in wanted.items()}
    missing = [purpose for purpose, column in found.items() if column is None]
    if missing:
        raise ImportProblem(
            f"{hint} Missing: {', '.join(missing)}. Columns found: {', '.join(table.columns)}."
        )
    return found


def _plain(header: str) -> str:
    without_unit = re.sub(r"[(\[].*?[)\]]", "", header)
    return re.sub(r"[^a-z0-9]", "", HEADER_OFFSET.sub("", without_unit).lower())


def read_times(
    texts: pd.Series, tz: str, date_order: DateOrder, report: ImportReport, groups: pd.Series | None = None
) -> pd.Series:
    """Return UTC times. The name of `texts` is its column header, and the report gets the notes."""
    zone = _zone_in_header(texts.name)
    try:
        times, notes = to_utc(texts, zone or tz, date_order, groups)
    except ImportProblem as problem:
        raise ImportProblem(f"Column {texts.name}: {problem}") from problem
    if zone:
        report.notes.append(
            f"Column {texts.name}: the header says {zone}, so the plant time zone was not used."
        )
    report.notes += [f"Column {texts.name}: {note}" for note in notes]
    return times


def _zone_in_header(header: str) -> str | None:
    found = HEADER_OFFSET.search(header)
    if not found:
        return None
    sign, hours, minutes = found.groups()
    return f"UTC{sign}{int(hours):02d}:{minutes or '00'}" if sign else "UTC"


def require_names(table: pd.DataFrame, column: str, what: str) -> None:
    unnamed = table.index[table[column] == ""]
    if len(unnamed):
        raise ImportProblem(f"Row {unnamed[0]} has no {what} name.")
