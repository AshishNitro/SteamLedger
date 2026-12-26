from datetime import date, datetime, time

import pandas as pd
import pytest

from app.importer.historian import parse_historian
from app.importer.types import ImportProblem

BERLIN = "Europe/Berlin"


def rows(readings):
    return [
        (tag, ts.strftime("%Y-%m-%d %H:%M"), value) for tag, ts, value in readings.itertuples(index=False)
    ]


def test_wide_file(write):
    result = parse_historian(
        write(
            "Timestamp,FI-1,TI-1\n2026-05-01 00:00,10.5,64\n"
            "2026-05-01 00:05,10.6,\n2026-05-01 00:10,10.7,65\n"
        ),
        BERLIN,
    )
    assert rows(result.readings) == [
        ("FI-1", "2026-04-30 22:00", 10.5),
        ("FI-1", "2026-04-30 22:05", 10.6),
        ("FI-1", "2026-04-30 22:10", 10.7),
        ("TI-1", "2026-04-30 22:00", 64.0),
        ("TI-1", "2026-04-30 22:10", 65.0),
    ]
    report = result.report
    assert (report.rows_read, report.duplicate_rows, report.not_numeric, report.rejected_times) == (
        3,
        0,
        0,
        0,
    )
    assert report.interval_seconds == 300
    assert report.start == pd.Timestamp("2026-04-30 22:00", tz="UTC")
    assert report.end == pd.Timestamp("2026-04-30 22:10", tz="UTC")
    assert report.tags == ["FI-1", "TI-1"]
    assert report.notes == []


def test_long_file(write):
    result = parse_historian(
        write(
            "Tag,Timestamp,Value,Quality\n"
            "FI-1,01-May-26 00:00:00,10.5,Good\nTI-1,01-May-26 00:00:00,64,Good\n"
            "FI-1,01-May-26 00:05:00,Bad,Bad\nTI-1,01-May-26 00:05:00,65,Good\n"
        ),
        "UTC",
    )
    assert rows(result.readings) == [
        ("FI-1", "2026-05-01 00:00", 10.5),
        ("TI-1", "2026-05-01 00:00", 64.0),
        ("TI-1", "2026-05-01 00:05", 65.0),
    ]
    assert result.report.notes == ["Values that the historian marked as bad, not imported: 1."]


def test_european_export(write):
    result = parse_historian(
        write("Datum;Uhrzeit;FI-1\n30.04.2026;23:55;1.010,5\n01.05.2026;00:00;998,25\n", encoding="cp1252"),
        BERLIN,
    )
    assert rows(result.readings) == [
        ("FI-1", "2026-04-30 21:55", 1010.5),
        ("FI-1", "2026-04-30 22:00", 998.25),
    ]


def test_historian_text_is_a_gap_and_never_zero(write):
    words = ["Bad", "No Data", "I/O Timeout", "Calc Failed", "#N/A", "NaN", "inf"]
    lines = [f"2026-05-01 00:{minute:02d},{word}" for minute, word in enumerate(words)]
    result = parse_historian(
        write("\n".join(["Time,FI-1", *lines, "2026-05-01 00:07,5", "2026-05-01 00:08,"])), "UTC"
    )
    assert rows(result.readings) == [("FI-1", "2026-05-01 00:07", 5.0)]
    assert result.report.not_numeric == 7


def test_heading_rows_under_the_header_are_not_data(write):
    result = parse_historian(
        write("Time,FI-1,TI-1\n,Feed flow,Top\n,t/h,degC\n2026-05-01 00:00,1,2\n"), "UTC"
    )
    assert result.report.rows_read == 1
    assert result.report.rejected_times == 0
    assert result.report.notes == [
        "Rows with units or descriptions under the header, not imported as data: 2."
    ]


def test_text_columns_are_named_and_not_counted_as_bad_values(write):
    result = parse_historian(
        write("Time,FI-1,PUMP,NOTE\n2026-05-01 00:00,1,TRUE,\n2026-05-01 00:05,2,FALSE,\n"), "UTC"
    )
    assert result.report.tags == ["FI-1"]
    assert result.report.not_numeric == 0
    assert result.report.notes == ["Tags without numbers, not imported: PUMP, NOTE."]


def test_repeated_rows_are_counted_and_the_first_value_stays(write):
    result = parse_historian(
        write(
            "Time,FI-1\n2026-05-01 00:00,1\n2026-05-01 00:05,Bad\n2026-05-01 00:05,2\n2026-05-01 00:00,9\n"
            "2026-05-01 00:00,1\n"
        ),
        "UTC",
    )
    assert rows(result.readings) == [("FI-1", "2026-05-01 00:00", 1.0), ("FI-1", "2026-05-01 00:05", 2.0)]
    assert result.report.duplicate_rows == 3
    assert result.report.notes == [
        "Repeated values that differ from the first one for their tag and time: 1. The first value was kept."
    ]


def test_both_hours_at_the_clock_change_survive(write):
    lines = [
        "2026-10-25 01:30,1",
        "2026-10-25 02:00,2",
        "2026-10-25 02:30,3",
        "2026-10-25 02:00,4",
        "2026-10-25 02:30,5",
        "2026-10-25 03:00,6",
    ]
    result = parse_historian(write("\n".join(["Time,FI-1", *lines])), BERLIN)
    assert rows(result.readings) == [
        ("FI-1", "2026-10-24 23:30", 1.0),
        ("FI-1", "2026-10-25 00:00", 2.0),
        ("FI-1", "2026-10-25 00:30", 3.0),
        ("FI-1", "2026-10-25 01:00", 4.0),
        ("FI-1", "2026-10-25 01:30", 5.0),
        ("FI-1", "2026-10-25 02:00", 6.0),
    ]
    assert result.report.duplicate_rows == 0


def test_a_utc_header_wins_over_the_plant_zone(write):
    result = parse_historian(write("Timestamp (UTC),FI-1\n2026-05-01 00:00,1\n2026-05-01 00:05,2\n"), BERLIN)
    assert rows(result.readings)[0] == ("FI-1", "2026-05-01 00:00", 1.0)
    assert result.report.notes == [
        "Column Timestamp (UTC): the header says UTC, so the plant time zone was not used."
    ]


def test_a_fixed_offset_in_the_header_is_used(write):
    result = parse_historian(write("Time (UTC+1),FI-1\n2026-07-01 00:00,1\n"), BERLIN)
    assert rows(result.readings) == [("FI-1", "2026-06-30 23:00", 1.0)]


def test_irregular_data_has_no_interval(write):
    result = parse_historian(
        write("Date,T1\n2000-08-21,1\n2000-08-23,2\n2000-08-26,3\n2000-08-30,4\n"), "UTC"
    )
    assert result.report.interval_seconds is None
    assert result.report.notes == ["The time between values is not regular."]


def test_excel_file(write_xlsx):
    path = write_xlsx(
        {"Data": [["Time", "FI-1"], [datetime(2026, 5, 1, 0, 0), 1.5], [datetime(2026, 5, 1, 0, 5), "Bad"]]}
    )
    result = parse_historian(path, BERLIN)
    assert rows(result.readings) == [("FI-1", "2026-04-30 22:00", 1.5)]
    assert result.report.not_numeric == 1


def test_excel_file_with_date_and_time_in_two_columns(write_xlsx):
    path = write_xlsx(
        {
            "Data": [
                ["Date", "Time", "FI-1"],
                [date(2026, 5, 1), time(0, 0), 1.5],
                [date(2026, 5, 1), time(23, 55), 1.6],
            ]
        }
    )
    assert rows(parse_historian(path, "UTC").readings) == [
        ("FI-1", "2026-05-01 00:00", 1.5),
        ("FI-1", "2026-05-01 23:55", 1.6),
    ]


def test_rows_in_any_order_give_the_same_readings(write):
    lines = [f"2026-05-01 {hour:02d}:00,{hour}" for hour in range(6)]
    in_order = parse_historian(write("\n".join(["Time,FI-1", *lines])), BERLIN)
    mixed = parse_historian(write("\n".join(["Time,FI-1", *lines[3:], *lines[2::-1]])), BERLIN)
    assert rows(mixed.readings) == rows(in_order.readings)
    assert mixed.report.interval_seconds == 3600


def test_an_unsorted_file_cannot_separate_the_repeated_hour(write):
    """02:30 stands above 02:00 because nothing is sorted, and not because the clock went back."""
    clocks = ["03:00", "02:30", "01:30", "02:00", "03:30"]
    lines = [f"2026-10-25 {clock},{number}" for number, clock in enumerate(clocks)]
    result = parse_historian(write("\n".join(["Time,FI-1", *lines])), BERLIN)
    assert result.readings["value"].tolist() == [2, 0, 4]
    assert result.report.rejected_times == 2


@pytest.mark.parametrize("header", ["timestamp_utc", "Timestamp UTC", "Time_UTC"])
def test_a_utc_header_needs_no_brackets(write, header):
    result = parse_historian(write(f"{header},FI-1\n2026-07-01 00:00,1\n"), BERLIN)
    assert rows(result.readings) == [("FI-1", "2026-07-01 00:00", 1.0)]


@pytest.mark.parametrize("zone", [BERLIN, "America/New_York"])
@pytest.mark.parametrize("day", ["0001-01-01", "0026-05-01", "1970-01-01", "9999-12-31"])
def test_a_placeholder_date_is_not_a_reading(write, zone, day):
    result = parse_historian(write(f"Time,FI-1\n2026-05-01 00:00,1\n{day} 23:59,2\n"), zone)
    assert result.readings["value"].tolist() == [1.0]
    assert result.report.rejected_times == 1


@pytest.mark.parametrize("tags", [["TAG001", "TAG002"], ["Tag 1"], ["Signal-7", "VALUE1"]])
def test_numbered_tag_names_are_not_mistaken_for_the_tag_column(write, tags):
    """Plants that share data often replace the real names with numbers."""
    values = ",".join("5" for _ in tags)
    result = parse_historian(write(f"Time,{','.join(tags)}\n2026-05-01 00:00,{values}\n"), "UTC")
    assert result.report.tags == tags


def test_a_very_wide_file_keeps_every_tag_apart(write):
    tags = [f"TI-{number}" for number in range(999)]
    first, second = (",".join(str(row * number) for number in range(999)) for row in (1, 2))
    text = f"Time,{','.join(tags)}\n2026-05-01 00:00,{first}\n2026-05-01 00:05,{second}\n"
    result = parse_historian(write(text), "UTC")
    assert result.report.tags == tags
    assert result.readings.query("tag == 'TI-998'")["value"].tolist() == [998, 1996]


@pytest.mark.parametrize(
    ("text", "message"),
    [
        ("Sensor,Time,Value\nA,2026-05-01 00:00,1\nB,2026-05-01 00:00,50\n", "column Value but no .*Tag"),
        ("Batch,FI-1\n7,1\n", "no time column.*Batch, FI-1"),
        ("Time,FI-1\n2026-05-01 00:00,Bad\n", "no numbers"),
        ("Tag,Time,Value\n,2026-05-01 00:00,1\n", "Row 2 has no tag name"),
        ("Time,FI-1\n03/04/2026 00:00,1\n", "Column Time: .*Choose the date order"),
        ("Time,Timestamp,Datetime,FI-1\n1,2026-05-01,2026-05-01,1\n", "Timestamp and Datetime"),
        ("Date,Time\n2026-05-01,00:00\n", "no column with values"),
        ("Tag,Time,Reading\nFI-1,2026-05-01 00:00,1\n", "column Tag but no column named Value"),
    ],
)
def test_explains_what_is_wrong(write, text, message):
    with pytest.raises(ImportProblem, match=message):
        parse_historian(write(text), "UTC")


def test_values_that_the_historian_marked_as_bad_are_not_imported(write):
    path = write(
        "Tag,Timestamp,Value,Quality,Status\n"
        "FI-1,2026-05-01 00:00,10,Good,0\nFI-1,2026-05-01 00:05,99,Bad,1\n"
        "FI-1,2026-05-01 00:10,98,BAD - Comm Fail,1\nFI-1,2026-05-01 00:15,11,Uncertain,0\n"
    )
    result = parse_historian(path, "UTC")
    assert result.readings["value"].tolist() == [10, 11]
    assert result.report.notes == ["Values that the historian marked as bad, not imported: 2."]


def test_a_value_with_two_bad_marks_counts_once(write):
    rows = "FI-1,2026-05-01 00:00,9,Bad,Bad\nFI-1,2026-05-01 00:05,1,Good,Good\n"
    path = write("Tag,Time,Value,Quality,Status\n" + rows)
    result = parse_historian(path, "UTC")
    assert result.report.notes == ["Values that the historian marked as bad, not imported: 1."]


def test_bad_marks_also_count_in_a_file_with_one_column_for_each_tag(write):
    """The app tells users to rename Value to the tag name when a file has one tag."""
    path = write("Time,FI-1,TI-1,Quality\n2026-05-01 00:00,10,64,Good\n2026-05-01 00:05,99,98,Bad\n")
    result = parse_historian(path, "UTC")
    assert result.readings["value"].tolist() == [10, 64]
    assert result.report.notes == [
        "Values that the historian marked as bad, not imported: 2.",
        "Tags without numbers, not imported: Quality.",
    ]
