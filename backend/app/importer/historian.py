"""Historian exports: one column per tag, or one row per tag and time."""

from pathlib import Path

import pandas as pd

from .columns import find_column, read_times, require_names
from .measurements import collect
from .read import read_table
from .types import DateOrder, HistorianImport, ImportProblem, ImportReport

TAG = {"tag", "tagname", "tagid", "point", "pointname", "signal"}
VALUE = {"value", "wert"}
QUALITY = {"quality", "status"}
DATE_AND_TIME = {"timestamp", "datetime", "dateandtime", "localtime", "zeitstempel"}
DATE = {"date", "datum"}
CLOCK = {"time", "zeit", "uhrzeit"}


def parse_historian(path: Path, tz: str, date_order: DateOrder = "auto") -> HistorianImport:
    report = ImportReport()
    table = read_table(path)
    tag, value = find_column(table, TAG), find_column(table, VALUE)
    if tag and not value:
        raise ImportProblem(f"The file has the tag column {tag} but no column named Value.")
    if value and not tag:
        # Without the names, the values of different tags would be mixed into one.
        raise ImportProblem(
            f"The file has the column {value} but no column with tag names. Name that column Tag. "
            f"If the file has one tag only, rename {value} to the name of the tag."
        )
    times, time_columns = _time_texts(table)
    table = _drop_headings(table, times, report)
    times = times[table.index]
    table = table.drop(columns=time_columns)
    report.rows_read = len(table)
    _empty_bad_values(table, value, report)
    if tag and value:
        samples = _long(table, tag, value, times, tz, date_order, report)
    else:
        samples = _wide(table, times, tz, date_order, report)

    readings = collect(samples, "tag", "ts", report)
    report.interval_seconds = _usual_interval(readings, report)
    return HistorianImport(readings, report)


def _time_texts(table: pd.DataFrame) -> tuple[pd.Series, list[str]]:
    complete = find_column(table, DATE_AND_TIME)
    if complete:
        return table[complete], [complete]
    date, clock = find_column(table, DATE), find_column(table, CLOCK)
    if date and clock:
        day = table[date].str.removesuffix("T00:00:00")  # Excel stores a date as midnight of that day
        return (day + " " + table[clock]).str.strip().rename(f"{date} and {clock}"), [date, clock]
    if date or clock:
        return table[date or clock], [date or clock]
    raise ImportProblem(
        f"The file has no time column. Name it Time or Timestamp. Columns found: {', '.join(table.columns)}."
    )


def _drop_headings(table: pd.DataFrame, times: pd.Series, report: ImportReport) -> pd.DataFrame:
    """Some exports put units or descriptions between the header and the data."""
    before_data = ~times.str.contains(r"\d").cummax()
    has_number = table[before_data].apply(pd.to_numeric, errors="coerce").notna().any(axis=1)
    headings = has_number.index[~has_number.cummax()]
    if len(headings):
        report.notes.append(
            f"Rows with units or descriptions under the header, not imported as data: {len(headings)}."
        )
    return table.drop(index=headings)


def _empty_bad_values(table: pd.DataFrame, value: str | None, report: ImportReport) -> None:
    """Some exports mark each row as good or bad. Without a value column, a mark is for the whole row."""
    marks = [column for column in table.columns if _is_quality(column)]
    values = [value] if value else [column for column in table.columns if column not in marks]
    is_bad = table[marks].apply(lambda column: column.str.lower().str.startswith("bad")).any(axis=1)
    if is_bad.any():
        table.loc[is_bad, values] = ""
        report.notes.append(
            f"Values that the historian marked as bad, not imported: {is_bad.sum() * len(values):,}."
        )


def _is_quality(column: str) -> bool:
    return column.lower() in QUALITY


def _wide(
    table: pd.DataFrame, texts: pd.Series, tz: str, date_order: DateOrder, report: ImportReport
) -> pd.DataFrame:
    if table.columns.empty:
        raise ImportProblem("The file has no column with values.")
    times = read_times(texts, tz, date_order, report)
    report.rejected_times = int(times.isna().sum())
    report.duplicate_rows = int(times.dropna().duplicated().sum())
    columns = {tag: pd.DataFrame({"ts": times, "text": table[tag]}) for tag in table.columns}
    return pd.concat(columns, names=["tag"]).reset_index(level="tag")


def _long(
    table: pd.DataFrame,
    tag: str,
    value: str,
    texts: pd.Series,
    tz: str,
    date_order: DateOrder,
    report: ImportReport,
) -> pd.DataFrame:
    require_names(table, tag, "tag")
    times = read_times(texts, tz, date_order, report, groups=table[tag])
    samples = pd.DataFrame({"tag": table[tag], "ts": times, "text": table[value]})
    report.rejected_times = int(times.isna().sum())
    report.duplicate_rows = int(samples.dropna(subset="ts").duplicated(["tag", "ts"]).sum())
    unused = [column for column in table.columns if column not in (tag, value) and not _is_quality(column)]
    if unused:
        report.notes.append(f"Columns that were not used: {', '.join(unused)}.")
    return samples


def _usual_interval(readings: pd.DataFrame, report: ImportReport) -> float | None:
    same_tag = readings["tag"] == readings["tag"].shift()
    steps = readings["ts"].diff()[same_tag].dt.total_seconds()
    if steps.empty:
        return None
    shares = steps.value_counts(normalize=True)
    if shares.iloc[0] < 0.5:
        report.notes.append("The time between values is not regular.")
        return None
    return float(shares.index[0])
