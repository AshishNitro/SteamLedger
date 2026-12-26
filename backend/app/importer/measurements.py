"""The common last step for historian and laboratory values."""

import pandas as pd

from .numeric import to_numbers
from .types import ImportProblem, ImportReport


def collect(samples: pd.DataFrame, name: str, time: str, report: ImportReport) -> pd.DataFrame:
    """Replace the `text` column with numbers and keep the first value for each name and time.

    `samples` is in file order. The report gets the counts, the time range, and the names.
    """
    samples = samples.assign(value=to_numbers(samples["text"]))
    has_numbers = samples["value"].notna().groupby(samples[name], sort=False).any()
    if not has_numbers.any():
        raise ImportProblem("The file has no numbers in its value columns.")
    empty = has_numbers.index[~has_numbers].tolist()
    if empty:
        report.notes.append(f"Tags without numbers, not imported: {_shorten(empty)}.")
    samples = samples[samples[name].map(has_numbers)]
    report.not_numeric = int((samples["value"].isna() & (samples["text"] != "")).sum())
    report.tags = has_numbers.index[has_numbers].tolist()

    samples = samples.drop(columns="text").dropna(subset=[time, "value"])
    if samples.empty:
        raise ImportProblem("No value in the file has a usable time.")
    keys = [name, time]
    repeated = samples[samples.duplicated(keys, keep=False)]
    differing = int((repeated["value"] != repeated.groupby(keys)["value"].transform("first")).sum())
    if differing:
        report.notes.append(
            f"Repeated values that differ from the first one for their tag and time: {differing:,}. "
            "The first value was kept."
        )
    kept = samples.drop_duplicates(keys).sort_values(keys, ignore_index=True)
    report.start, report.end = kept[time].min(), kept[time].max()
    return kept


def _shorten(names: list[str], limit: int = 8) -> str:
    more = f", and {len(names) - limit} more" if len(names) > limit else ""
    return ", ".join(names[:limit]) + more
