import math

import pandas as pd
import pytest

from app.importer.numeric import to_numbers
from app.importer.types import ImportProblem


def parse(*texts):
    return to_numbers(pd.Series(texts, dtype=str)).tolist()


def same(actual, expected):
    return all(a == e or (math.isnan(a) and math.isnan(e)) for a, e in zip(actual, expected, strict=True))


@pytest.mark.parametrize(
    ("texts", "expected"),
    [
        (["1.5", "-2", "+3", "1.5E-3", ".5"], [1.5, -2, 3, 0.0015, 0.5]),
        (["1,5", "-0,25", "12"], [1.5, -0.25, 12]),
        (["1.234,5", "1.234"], [1234.5, 1234]),
        (["1,234.5", "1,234"], [1234.5, 1234]),
        (["1,234,567", "2.5"], [1234567, 2.5]),
        (["12,34,567.8", "1.5"], [1234567.8, 1.5]),
        (["0,125", "3,125"], [0.125, 3.125]),
        (["12.345", "6.789"], [12.345, 6.789]),
        (["998,5", "1 010,5", "12\u00a0345,5", "1\u202f234\u202f567"], [998.5, 1010.5, 12345.5, 1234567]),
        (["998.5", "1'010.5", "-1’010.5"], [998.5, 1010.5, -1010.5]),
        (["1.5", "\u22122.5"], [1.5, -2.5]),
    ],
)
def test_reads_both_decimal_styles(texts, expected):
    assert parse(*texts) == pytest.approx(expected)


def test_text_is_never_a_number():
    texts = [
        "Bad",
        "No Data",
        "I/O Timeout",
        "Calc Failed",
        "#N/A",
        "NaN",
        "inf",
        "-Infinity",
        "TRUE",
        "",
        "1_000",
        "0x1F",
        "1,2,3",
        "12 5",
        "10 20 300",
        "5",
    ]
    assert same(parse(*texts), [math.nan] * 15 + [5.0])


def test_one_clear_value_settles_the_style_for_the_whole_file():
    assert parse("1,234", "2,345", "0,5") == [1.234, 2.345, 0.5]


@pytest.mark.parametrize("texts", [["1,234", "5,678"], ["1,234", "12.345"]])
def test_stops_when_a_comma_can_be_decimal_or_thousands(texts):
    with pytest.raises(ImportProblem, match="decimal comma or a thousands separator"):
        parse(*texts)


def test_stops_when_the_file_mixes_styles():
    with pytest.raises(ImportProblem, match="mixes decimal commas and decimal points"):
        parse("1,5", "2.5")
