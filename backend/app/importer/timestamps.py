"""Turn the time text of a plant file into UTC. A time that is not certain is rejected, never guessed."""

import numpy as np
import pandas as pd

from .types import DateOrder, ImportProblem

# Exports write dates such as 0001-01-01, 1970-01-01, or 9999-12-31 when they have no time.
FIRST_YEAR, LAST_YEAR = 1980, 2100
EXCEL_DAY_ZERO = pd.Timestamp("1899-12-30")
EXCEL_DAY = r"[2-7]\d{4}(?:[.,]\d+)?"
CLOCK = r"\d{1,2}:\d{2}(?::\d{2}(?:[.,]\d+)?)?(?: ?[AaPp][Mm])?"
DATE_TIME = (
    r"^(?P<first>\d{1,4})[-/. ](?P<second>\d{1,2}|[A-Za-z]{3,9})[-/. ](?P<third>\d{1,4})"
    r"(?:[T ,]+(?P<hour>\d{1,2}):(?P<minute>\d{2})(?::(?P<seconds>\d{2}(?:[.,]\d+)?))?"
    r"\s*(?P<half>[AaPp][Mm])?\s*(?P<offset>Z|UTC|GMT|[+-]\d{2}(?::?\d{2})?)?)?$"
)
MONTHS = {
    name: number
    for number, names in enumerate(
        (
            "jan january",
            "feb february",
            "mar march",
            "apr april",
            "may",
            "jun june",
            "jul july",
            "aug august",
            "sep sept september",
            "oct october",
            "nov november",
            "dec december",
        ),
        start=1,
    )
    for name in names.split()
}


def to_utc(
    values: pd.Series, tz: str, date_order: DateOrder, groups: pd.Series | None
) -> tuple[pd.Series, list[str]]:
    """Return UTC times with NaT for each rejected row, and notes that say why rows were rejected.

    `values` is text, indexed by file row and in file order. `groups` separates tags in a long file.
    """
    codes, unique = pd.factorize(values)
    first_rows = values.index[np.unique(codes, return_index=True)[1]]
    clock, is_utc = _parse(pd.Series(unique, index=first_rows, dtype=str), date_order)
    clock = pd.Series(clock.to_numpy()[codes], index=values.index)
    is_utc = is_utc.to_numpy()[codes]

    first, second = _both_passes(clock, tz)
    repeated = (first != second) & first.notna() & ~is_utc
    in_second = _in_second_pass(clock, repeated, groups)
    unclear = repeated & in_second.isna()
    skipped = clock.notna() & first.isna() & ~is_utc

    local = first.mask(in_second.fillna(False).astype(bool), second).mask(unclear)
    times = local.where(~is_utc, clock.dt.tz_localize("UTC")).dt.as_unit("us")
    notes = [
        f"{reason}, not imported: {rows.sum():,}. The first is row {rows.idxmax()}."
        for rows, reason in (
            (clock.isna(), "Rows with a time that cannot be read"),
            (skipped, "Rows in the hour that is skipped when daylight saving starts"),
            (unclear, "Rows in the hour that repeats when daylight saving ends, without a sign of which one"),
        )
        if rows.any()
    ]
    return times, notes


def _parse(texts: pd.Series, date_order: DateOrder) -> tuple[pd.Series, pd.Series]:
    """Return times without a zone, and a mark for those that are UTC already."""
    filled = texts[texts != ""]
    if len(filled) and filled.str.fullmatch(EXCEL_DAY).all():
        days = pd.to_numeric(texts.str.replace(",", "."), errors="coerce")
        clock = EXCEL_DAY_ZERO + pd.to_timedelta((days * 86_400_000).round(), unit="ms")
        return clock, pd.Series(False, index=texts.index)
    if len(filled) and filled.str.fullmatch(CLOCK).all():
        raise ImportProblem(
            "The times have no date. Export the file with date and time, such as 2026-05-01 13:45."
        )

    parts = texts.str.extract(DATE_TIME)
    clock = _dates(parts, date_order) + _time_of_day(parts)
    if clock.isna().all():
        raise ImportProblem("The times cannot be read. Use a format such as 2026-05-01 13:45.")
    return clock - _offsets(parts["offset"]), parts["offset"].notna()


def _dates(parts: pd.DataFrame, date_order: DateOrder) -> pd.Series:
    first, third = (pd.to_numeric(parts[name]) for name in ("first", "third"))
    second = pd.to_numeric(parts["second"], errors="coerce")
    named_month = parts["second"].str.lower().map(MONTHS)

    year_first = parts["first"].str.len().eq(4) & parts["third"].str.len().le(2)
    year_last = parts["first"].str.len().le(2) & parts["third"].str.len().isin([2, 4])
    numeric = year_last & second.notna()
    short_year = year_last & parts["third"].str.len().eq(2)
    if first[short_year].nunique() < third[short_year].nunique():
        raise ImportProblem(
            "The year has two digits and its position is not clear. Export the year with four digits."
        )

    month_first = _is_month_first(first[numeric], second[numeric], date_order)
    month = named_month.fillna(first.where(numeric & month_first, second))
    day = third.where(year_first, second.where(numeric & month_first, first))
    year = first.where(year_first, third.where(~short_year, third + 2000))
    known = (year_first | year_last) & year.between(FIRST_YEAR, LAST_YEAR)
    return pd.to_datetime(
        pd.DataFrame({"year": year.where(known), "month": month, "day": day}).astype(float), errors="coerce"
    )


def _is_month_first(first: pd.Series, second: pd.Series, date_order: DateOrder) -> bool:
    day_first_only = first.index[(first > 12) & (second <= 12)]
    month_first_only = first.index[(second > 12) & (first <= 12)]
    if len(day_first_only) and len(month_first_only):
        raise ImportProblem(
            f"Row {day_first_only[0]} has the day first, but row {month_first_only[0]} has the month first. "
            "Export the file again with one date format."
        )
    if date_order == "day_first" and len(month_first_only):
        raise ImportProblem(f"Row {month_first_only[0]} does not fit the date order. Choose month first.")
    if date_order == "month_first" and len(day_first_only):
        raise ImportProblem(f"Row {day_first_only[0]} does not fit the date order. Choose day first.")
    if date_order == "auto" and len(first) and not len(day_first_only) and not len(month_first_only):
        raise ImportProblem("Dates such as 03/04/2026 can mean 3 April or 4 March. Choose the date order.")
    return date_order == "month_first" or len(month_first_only) > 0


def _time_of_day(parts: pd.DataFrame) -> pd.Series:
    hour = pd.to_numeric(parts["hour"]).fillna(0)
    minute = pd.to_numeric(parts["minute"]).fillna(0)
    seconds = pd.to_numeric(parts["seconds"].str.replace(",", ".")).fillna(0)
    half = parts["half"].str.lower()
    valid = (hour < 24) | ((hour == 24) & (minute == 0) & (seconds == 0))
    valid &= half.isna() | hour.between(1, 12)
    hour = hour.where(half.isna(), hour % 12 + 12 * half.eq("pm"))
    milliseconds = ((hour * 3600 + minute * 60 + seconds) * 1000).round()
    return pd.to_timedelta(milliseconds.where(valid & (minute < 60) & (seconds < 60)), unit="ms")


def _offsets(texts: pd.Series) -> pd.Series:
    parts = texts.str.extract(r"^(?P<sign>[+-])(?P<hours>\d{2}):?(?P<minutes>\d{2})?$")
    minutes = pd.to_numeric(parts["hours"]) * 60 + pd.to_numeric(parts["minutes"]).fillna(0)
    return pd.to_timedelta(minutes.where(parts["sign"] != "-", -minutes).fillna(0), unit="m")


def _both_passes(clock: pd.Series, tz: str) -> tuple[pd.Series, pd.Series]:
    """Read each local time twice: before and after the clock goes back. Most times give one answer."""
    before, after = (
        clock.dt.tz_localize(tz, ambiguous=np.full(len(clock), is_before), nonexistent="NaT").dt.tz_convert(
            "UTC"
        )
        for is_before in (True, False)
    )
    return before, after


def _in_second_pass(clock: pd.Series, repeated: pd.Series, groups: pd.Series | None) -> pd.Series:
    """True or False for each repeated time, and NA where the file does not show it."""
    answer = pd.Series(pd.NA, index=clock.index, dtype="boolean")
    tag = pd.Series(0, index=clock.index) if groups is None else groups
    affected = clock[tag.isin(tag[repeated])].dropna()
    for _, own in affected.groupby(tag[affected.index]):
        descending = own.iloc[-1] < own.iloc[0]
        hours = own[repeated[own.index]]
        for _, hour in hours.groupby(hours.dt.date):
            if not _is_in_place(own, hour, descending):
                continue
            later_in_file = _split_hour(hour, descending)
            if later_in_file is not None:
                answer[hour.index] = later_in_file != descending
    return answer


def _is_in_place(own: pd.Series, hour: pd.Series, descending: bool) -> bool:
    """False when the rows around the hour show that the file is not sorted. Then its order proves nothing."""
    first, last = own.index.get_indexer([hour.index[0], hour.index[-1]])
    above, below = own.iloc[max(first - 1, 0) : first], own.iloc[last + 1 : last + 2]
    earlier, later = (below, above) if descending else (above, below)
    unbroken = last - first + 1 == len(hour)
    return unbroken and (earlier < hour.min()).all() and (later > hour.max()).all()


def _split_hour(hour: pd.Series, descending: bool) -> pd.Series | None:
    """Mark the rows after the point where the clock jumps against the direction of the file."""
    steps = hour.diff()
    jumps = steps > pd.Timedelta(0) if descending else steps < pd.Timedelta(0)
    if jumps.sum() == 1:
        return jumps.cumsum().astype(bool)
    hourly_data = len(hour) == 2 and hour.nunique() == 1
    if hourly_data:
        return pd.Series([False, True], index=hour.index)
    return None
