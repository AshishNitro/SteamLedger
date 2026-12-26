"""Laboratory results: one row per test and sample."""

from pathlib import Path

import pandas as pd

from .columns import find_column, find_required, read_times, require_names
from .measurements import collect
from .read import read_table
from .types import DateOrder, ImportProblem, ImportReport, LabImport

REQUIRED = {
    "sample_time": {"sampletime", "sampletimestamp", "sampledat", "sampledatetime"},
    "test": {"test", "testname", "analysis", "parameter"},
    "value": {"value", "result", "wert"},
}
RESULT_TIME = {"resulttime", "resulttimestamp", "reportedat", "analysistime"}
UNIT = {"unit", "units", "uom", "einheit"}
HINT = (
    "A laboratory file needs the columns sample_time, test, and value. The time must be when the sample was "
    "taken, not when the result was ready."
)


def parse_lab(path: Path, tz: str, date_order: DateOrder = "auto") -> LabImport:
    table = read_table(path)
    report = ImportReport(rows_read=len(table))
    # The hint explains the time, because a result time in its place would join the wrong operating period.
    column = find_required(table, REQUIRED, HINT)
    unit, result_time = find_column(table, UNIT), find_column(table, RESULT_TIME)
    test = table[column["test"]]
    require_names(table, column["test"], "test")

    samples = pd.DataFrame(
        {
            "test": test,
            "unit": table[unit] if unit else "",
            "sample_time": read_times(table[column["sample_time"]], tz, date_order, report, groups=test),
            "result_time": pd.Series(pd.NaT, index=table.index, dtype="datetime64[us, UTC]"),
            "text": table[column["value"]],
        }
    )
    if result_time:
        filled = table.loc[table[result_time] != "", result_time]
        if len(filled):
            samples["result_time"] = read_times(filled, tz, date_order, report, groups=test[filled.index])
    _check_units(samples)
    report.rejected_times = int(samples["sample_time"].isna().sum())
    report.duplicate_rows = int(
        samples.dropna(subset="sample_time").duplicated(["test", "sample_time"]).sum()
    )
    early = int((samples["result_time"] < samples["sample_time"]).sum())
    if early:
        report.notes.append(
            f"Results with a result time before the sample time: {early:,}. Check the two time columns."
        )
    return LabImport(collect(samples, "test", "sample_time", report), report)


def _check_units(samples: pd.DataFrame) -> None:
    units = samples.groupby("test")["unit"].nunique()
    if (units > 1).any():
        raise ImportProblem(f"The test {units.idxmax()} has more than one unit. Use one unit for each test.")
