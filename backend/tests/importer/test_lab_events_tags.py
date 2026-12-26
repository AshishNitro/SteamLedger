import pandas as pd
import pytest

from app.engine.types import Event
from app.importer.events import parse_events
from app.importer.historian import parse_historian
from app.importer.lab import parse_lab
from app.importer.tag_list import parse_tag_list
from app.importer.types import ImportProblem, TagListRow

BERLIN = "Europe/Berlin"


def at(text):
    return pd.Timestamp(text, tz="UTC")


def test_lab_results_use_the_sample_time(write):
    result = parse_lab(
        write(
            "Sample time;Result time;Test;Value;Unit\n13.05.2026 08:00;13.05.2026 10:15;Purity;99,61;wt%\n"
            "13.05.2026 14:00;;Purity;99,58;wt%\n13.05.2026 14:00;13.05.2026 16:00;Purity;99,58;wt%\n"
            "13.05.2026 14:00;13.05.2026 16:00;Feed methanol;<0,1;wt%\n"
            "13.05.2026 20:00;;Feed methanol;40,2;wt%\n"
        ),
        BERLIN,
    )
    assert result.results.columns.tolist() == ["test", "unit", "sample_time", "result_time", "value"]
    assert result.results["test"].tolist() == ["Feed methanol", "Purity", "Purity"]
    assert result.results["value"].tolist() == [40.2, 99.61, 99.58]
    assert result.results["sample_time"].tolist() == [
        at("2026-05-13 18:00"),
        at("2026-05-13 06:00"),
        at("2026-05-13 12:00"),
    ]
    assert result.results["result_time"].iloc[1] == at("2026-05-13 08:15")
    assert pd.isna(result.results["result_time"].iloc[2])
    report = result.report
    assert (report.rows_read, report.duplicate_rows, report.not_numeric, report.rejected_times) == (
        5,
        1,
        1,
        0,
    )
    assert report.tags == ["Purity", "Feed methanol"]


def test_lab_result_before_its_sample_is_reported(write):
    result = parse_lab(
        write("sample_time,result_time,test,value\n2026-05-13 08:00,2026-05-13 07:00,Purity,99\n"), "UTC"
    )
    assert result.report.notes == [
        "Results with a result time before the sample time: 1. Check the two time columns."
    ]


@pytest.mark.parametrize(
    ("text", "message"),
    [
        ("time,test,value\n2026-05-13 08:00,Purity,99\n", "when the sample was taken.*Missing: sample_time"),
        (
            "sample_time,test,value,unit\n2026-05-13 08:00,Purity,99,wt%\n2026-05-14 08:00,Purity,1,ppm\n",
            "Purity has more than one unit",
        ),
        ("sample_time,test,value\n2026-05-13 08:00,Purity,pending\n", "no numbers"),
        ("sample_time,test,value\n2026-05-13 08:00,,99\n", "Row 2 has no test name"),
    ],
)
def test_lab_problems(write, text, message):
    with pytest.raises(ImportProblem, match=message):
        parse_lab(write(text), "UTC")


def test_events(write):
    result = parse_events(
        write(
            "Type,Start,End,Grade,Description\nShutdown,2026-06-10 06:00,2026-06-13 18:00,,Planned stop\n"
            "Grade change,2026-05-13 08:00,2026-05-13 12:00,B,\n"
            "Grade change,2026-05-13 08:00,2026-05-13 12:00,B,\n"
        ),
        BERLIN,
    )
    assert result.events == [
        Event("shutdown", at("2026-06-10 04:00"), at("2026-06-13 16:00"), None, "Planned stop"),
        Event("grade_change", at("2026-05-13 06:00"), at("2026-05-13 10:00"), "B", ""),
    ]
    assert (result.report.rows_read, result.report.duplicate_rows) == (3, 1)
    assert (result.report.start, result.report.end) == (at("2026-05-13 06:00"), at("2026-06-13 16:00"))


@pytest.mark.parametrize(
    ("row", "message"),
    [
        ("holiday,2026-05-13 08:00,2026-05-13 12:00,", "Row 2 .*holiday.*shutdown, grade_change"),
        ("shutdown,2026-05-13 12:00,2026-05-13 08:00,", "Row 2 ends before it starts"),
        ("grade_change,2026-05-13 08:00,2026-05-13 08:00,B", "Row 2 starts and ends at the same time"),
        ("shutdown,2026-05-13 08:00,9999-12-31 00:00,", "Row 2 has no valid end time"),
        ("grade_change,2026-05-13 08:00,2026-05-13 12:00,", "Row 2 .*needs the new grade"),
        ("shutdown,2026-05-13 08:00,,", "Row 2 has no valid end time"),
        ("shutdown,2026-10-25 02:30,2026-10-25 12:00,", "Row 2 has no valid start time.*offset"),
    ],
)
def test_one_wrong_event_stops_the_import(write, row, message):
    good = "shutdown,2026-07-01 08:00,2026-07-01 12:00,"
    with pytest.raises(ImportProblem, match=message):
        parse_events(write(f"type,start,end,grade\n{row}\n{good}\n"), BERLIN)


def test_overlapping_events_stay_separate(write):
    result = parse_events(
        write(
            "type,start,end\nshutdown,2026-05-13 08:00,2026-05-13 12:00\n"
            "calibration,2026-05-13 10:00,2026-05-13 14:00\nshutdown,2026-05-13 11:00,2026-05-13 13:00\n"
        ),
        "UTC",
    )
    assert [(event.type, event.start.hour, event.end.hour) for event in result.events] == [
        ("shutdown", 8, 12),
        ("calibration", 10, 14),
        ("shutdown", 11, 13),
    ]


HISTORIAN = "Time,FI-1\n2026-05-13 08:00,1\n"
LONG = "Tag,Time,Value\nFI-1,2026-05-13 08:00,1\nFI-1,2026-05-13 08:05,2\n"
LAB = "sample_time,test,value\n2026-05-13 08:00,Purity,99\n"
EVENTS = "type,start,end\nshutdown,2026-05-13 08:00,2026-05-13 12:00\n"
TAG_LIST = "Tag,Description,Unit\nFI-1,Feed flow,t/h\n"


@pytest.mark.parametrize(
    ("chosen", "text"),
    [
        *(("historian", text) for text in (LAB, EVENTS, TAG_LIST)),
        *(("lab", text) for text in (HISTORIAN, LONG, EVENTS, TAG_LIST)),
        *(("events", text) for text in (HISTORIAN, LONG, LAB, TAG_LIST)),
        *(("tag_list", text) for text in (HISTORIAN, LONG, LAB, EVENTS)),
    ],
)
def test_a_file_of_the_wrong_kind_is_refused(write, chosen, text):
    parsers = {
        "historian": lambda path: parse_historian(path, BERLIN),
        "lab": lambda path: parse_lab(path, BERLIN),
        "events": lambda path: parse_events(path, BERLIN),
        "tag_list": parse_tag_list,
    }
    with pytest.raises(ImportProblem):
        parsers[chosen](write(text))


def test_events_need_their_columns(write):
    with pytest.raises(ImportProblem, match="Missing: end"):
        parse_events(write("type,start\nshutdown,2026-05-13 08:00\n"), BERLIN)


def test_tag_list(write):
    result = parse_tag_list(
        write("Tag name;Description;Eng. Units\nFI-1;Feed flow;t/h\nTI-1;Top temperature;\n")
    )
    assert result.rows == [TagListRow("FI-1", "Feed flow", "t/h"), TagListRow("TI-1", "Top temperature", "")]
    assert result.report.tags == ["FI-1", "TI-1"]


@pytest.mark.parametrize(
    ("text", "message"),
    [
        ("Tag,Unit\nFI-1,t/h\nFI-1,kg/h\n", "FI-1 appears more than once"),
        ("Description,Unit\nFeed,t/h\n", "Missing: tag"),
        ("Tag,Unit\n,t/h\n", "Row 2 has no tag name"),
    ],
)
def test_tag_list_problems(write, text, message):
    with pytest.raises(ImportProblem, match=message):
        parse_tag_list(write(text))
