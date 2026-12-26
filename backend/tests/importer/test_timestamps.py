import pandas as pd
import pytest

from app.importer.timestamps import to_utc
from app.importer.types import ImportProblem

BERLIN = "Europe/Berlin"


def utc(texts, date_order="auto", groups=None):
    values = pd.Series(texts, index=range(2, len(texts) + 2))
    tags = None if groups is None else pd.Series(groups, index=values.index)
    times, notes = to_utc(values, BERLIN, date_order, tags)
    return [None if pd.isna(t) else t.strftime("%Y-%m-%d %H:%M:%S") for t in times], notes


@pytest.mark.parametrize(
    ("text", "expected"),
    [
        ("2026-05-01 13:45", "2026-05-01 11:45:00"),
        ("2026-05-01T13:45:30.5", "2026-05-01 11:45:30"),
        ("2026/05/01 13:45:30", "2026-05-01 11:45:30"),
        ("2026-05-01T13:45:00Z", "2026-05-01 13:45:00"),
        ("2026-05-01T13:45:00+05:30", "2026-05-01 08:15:00"),
        ("2026-05-01 13:45:00 -0400", "2026-05-01 17:45:00"),
        ("2026-05-01", "2026-04-30 22:00:00"),
        ("2026-05-01 24:00", "2026-05-01 22:00:00"),
        ("31.05.2026 13:45", "2026-05-31 11:45:00"),
        ("31/05/26 13:45", "2026-05-31 11:45:00"),
        ("05/31/2026 1:45 PM", "2026-05-31 11:45:00"),
        ("05/31/2026 12:05:00 AM", "2026-05-30 22:05:00"),
        ("01-May-26 13:45:00", "2026-05-01 11:45:00"),
        ("46143.5", "2026-05-01 10:00:00"),
    ],
)
def test_reads_common_formats(text, expected):
    assert utc([text])[0] == [expected]


def test_auto_uses_the_whole_column_to_find_the_date_order():
    assert utc(["03/04/2026", "13/04/2026"])[0] == ["2026-04-02 22:00:00", "2026-04-12 22:00:00"]
    assert utc(["03/04/2026", "03/13/2026"])[0] == ["2026-03-03 23:00:00", "2026-03-12 23:00:00"]


def test_stops_when_day_and_month_are_both_possible():
    with pytest.raises(ImportProblem, match=r"Choose the date order\.$"):
        utc(["03/04/2026", "04/04/2026"])


def test_uses_the_chosen_date_order():
    assert utc(["03/04/2026"], date_order="day_first")[0] == ["2026-04-02 22:00:00"]
    assert utc(["03/04/2026"], date_order="month_first")[0] == ["2026-03-03 23:00:00"]


def test_stops_when_the_chosen_order_does_not_fit():
    with pytest.raises(ImportProblem, match="Row 3 .*month first"):
        utc(["03/04/2026", "03/13/2026"], date_order="day_first")


def test_stops_when_dates_need_both_orders():
    with pytest.raises(ImportProblem, match="Row 2 .* row 3"):
        utc(["13/04/2026", "04/13/2026"])


def test_stops_when_a_two_digit_year_seems_to_come_first():
    with pytest.raises(ImportProblem, match="four digits"):
        utc(["26/05/13", "26/05/14", "26/05/15"])


def test_stops_when_times_have_no_date():
    with pytest.raises(ImportProblem, match="no date"):
        utc(["11:20:00", "11:20:30"])


def test_stops_when_no_time_is_readable():
    with pytest.raises(ImportProblem, match="cannot be read"):
        utc(["yesterday", "today"])


def test_rejects_single_bad_times_and_names_the_first_row():
    times, notes = utc(["2026-05-01 00:00", "not a time", "2026-02-30 00:00", ""])
    assert times == ["2026-04-30 22:00:00", None, None, None]
    assert notes == ["Rows with a time that cannot be read, not imported: 3. The first is row 3."]


def test_rejects_the_hour_that_does_not_exist_in_spring():
    times, notes = utc(["2026-03-29 01:55", "2026-03-29 02:00", "2026-03-29 02:30", "2026-03-29 03:00"])
    assert times == ["2026-03-29 00:55:00", None, None, "2026-03-29 01:00:00"]
    assert notes == [
        "Rows in the hour that is skipped when daylight saving starts, not imported: 2. The first is row 3."
    ]


AUTUMN = [
    "2026-10-25 01:30",
    "2026-10-25 02:00",
    "2026-10-25 02:30",
    "2026-10-25 02:00",
    "2026-10-25 02:30",
    "2026-10-25 03:00",
]
AUTUMN_UTC = [
    "2026-10-24 23:30:00",
    "2026-10-25 00:00:00",
    "2026-10-25 00:30:00",
    "2026-10-25 01:00:00",
    "2026-10-25 01:30:00",
    "2026-10-25 02:00:00",
]


def test_file_order_separates_the_repeated_hour_in_autumn():
    assert utc(AUTUMN)[0] == AUTUMN_UTC


def test_repeated_hour_in_a_descending_file():
    assert utc(AUTUMN[::-1])[0] == AUTUMN_UTC[::-1]


def test_a_repeated_row_inside_the_first_pass_does_not_split_the_hour():
    texts = AUTUMN[:3] + [AUTUMN[2]] + AUTUMN[3:]
    assert utc(texts)[0] == AUTUMN_UTC[:3] + [AUTUMN_UTC[2]] + AUTUMN_UTC[3:]


def test_hourly_data_has_the_same_time_twice():
    times, _ = utc(["2026-10-25 01:00", "2026-10-25 02:00", "2026-10-25 02:00", "2026-10-25 03:00"])
    assert times == [
        "2026-10-24 23:00:00",
        "2026-10-25 00:00:00",
        "2026-10-25 01:00:00",
        "2026-10-25 02:00:00",
    ]


def test_rejects_the_repeated_hour_when_the_file_has_it_once():
    times, notes = utc(["2026-10-25 01:30", "2026-10-25 02:00", "2026-10-25 02:30", "2026-10-25 03:00"])
    assert times == ["2026-10-24 23:30:00", None, None, "2026-10-25 02:00:00"]
    assert "daylight saving ends" in notes[0]


def test_repeated_hour_is_separated_per_tag():
    texts = [t for t in AUTUMN for _ in range(2)]
    groups = ["A", "B"] * len(AUTUMN)
    assert utc(texts, groups=groups)[0] == [t for t in AUTUMN_UTC for _ in range(2)]


def test_an_offset_settles_the_repeated_hour():
    assert utc(["2026-10-25 02:30+02:00", "2026-10-25 02:30+01:00"])[0] == [
        "2026-10-25 00:30:00",
        "2026-10-25 01:30:00",
    ]
