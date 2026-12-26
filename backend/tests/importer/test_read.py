import zipfile
from datetime import datetime

import pytest

from app.importer import read
from app.importer.read import read_table
from app.importer.types import ImportProblem


@pytest.mark.parametrize("delimiter", [",", ";", "\t"])
def test_detects_the_delimiter(write, delimiter):
    text = "\n".join(delimiter.join(row) for row in [["Time", "A", "B"], ["t1", " 1 ", "2"], ["t2", "3", ""]])
    table = read_table(write(text))
    assert table.columns.tolist() == ["Time", "A", "B"]
    assert table.to_numpy().tolist() == [["t1", "1", "2"], ["t2", "3", ""]]


def test_semicolon_wins_when_values_use_decimal_commas(write):
    table = read_table(write("Time;A;B\nt1;1,5;2,5\nt2;1,6;2,6\n"))
    assert table["A"].tolist() == ["1,5", "1,6"]


@pytest.mark.parametrize("encoding", ["utf-8", "utf-8-sig", "utf-16", "utf-16-le", "cp1252"])
def test_detects_the_encoding(write, encoding):
    table = read_table(write("Time,Kühler °C\nt1,5\n", encoding=encoding))
    assert table.columns.tolist() == ["Time", "Kühler °C"]


def test_skips_title_lines_and_keeps_file_row_numbers(write):
    text = "Export from historian;;\nSite;;\n\nTime;A;B\nt1;1;2\n\nt2;3;4\n"
    table = read_table(write(text))
    assert table.columns.tolist() == ["Time", "A", "B"]
    assert table.index.tolist() == [5, 7]


def test_empty_columns_at_the_end_are_ignored(write):
    table = read_table(write("Time,A,\nt1,1,\nt2,2,\n"))
    assert table.columns.tolist() == ["Time", "A"]


def test_quoted_cells_can_hold_the_delimiter(write):
    table = read_table(write('Tag,Description\nA,"Feed, cold"\nB,Steam\n'))
    assert table["Description"].tolist() == ["Feed, cold", "Steam"]


def test_reads_excel_numbers_dates_and_errors_as_text(write_xlsx):
    rows = [
        ["Export"],
        ["Time", "A", "B"],
        [datetime(2026, 5, 1, 0, 5), 1.25, "#N/A"],
        [None, None, None],
        [datetime(2026, 5, 1, 0, 10), 7, None],
    ]
    table = read_table(write_xlsx({"Data": rows, "Empty": []}))
    assert table.columns.tolist() == ["Time", "A", "B"]
    assert table.to_numpy().tolist() == [
        ["2026-05-01T00:05:00", "1.25", "#N/A"],
        ["2026-05-01T00:10:00", "7", ""],
    ]
    assert table.index.tolist() == [3, 5]


@pytest.mark.parametrize(
    ("content", "name", "message"),
    [
        (b"", "a.csv", "empty"),
        (b" \n\n", "a.csv", "empty"),
        (b"Time,A\n", "a.csv", "no rows under the header"),
        (b"PK\x03\x04rest", "a.csv", "Excel content"),
        (b"\x00\x01\x02\x03\x81binary\x00", "a.csv", "not a text file"),
        (b"Time,A\nt1,1\n", "a.xlsx", "not a valid .xlsx"),
        (b"\xd0\xcf\x11\xe0\xa1\xb1\x1a\xe1", "a.xlsx", "older Excel format"),
        (b"Time,A\nt1,1\n", "a.pdf", ".csv, .txt, or .xlsx"),
        (b"Flow\n1\n2\n", "a.csv", "only the column Flow.*Timestamp.*semicolon"),
        (b"2026-05-01 00:00,1\n2026-05-01 00:05,2\n", "a.csv", "no header row"),
        (b"Time,A\n2026-05-01 00:00,1,5\n2026-05-01 00:05,1,6\n", "a.csv", "decimal commas"),
        (
            b"Time,A\nt1,1\nt2,2\nt3,3\nt4,4\nt5,5\nt6,6,6\n",
            "a.csv",
            "Row 7 has more columns than the header",
        ),
        (b"Time,A,A\nt1,1,2\n", "a.csv", "two columns named A"),
        (b"Time,,B\nt1,1,2\n", "a.csv", "Column 2 has values but no name"),
    ],
)
def test_explains_files_that_it_cannot_read(tmp_path, content, name, message):
    path = tmp_path / name
    path.write_bytes(content)
    with pytest.raises(ImportProblem, match=message):
        read_table(path)


def test_a_tag_name_can_look_like_a_date(write):
    assert read_table(write("Time,FI-10-20-30\nt1,1\n")).columns.tolist() == ["Time", "FI-10-20-30"]


def test_refuses_excel_text_that_repeats_a_long_string(write_xlsx, monkeypatch):
    monkeypatch.setattr(read, "MAX_CHARACTERS", 1_000)
    with pytest.raises(ImportProblem, match="too large"):
        read_table(write_xlsx({"Data": [["Time", "A"], ["t1", "x" * 600], ["t2", "x" * 600]]}))


def test_explains_an_excel_file_with_one_column(write_xlsx):
    with pytest.raises(ImportProblem, match="only the column Flow.*Timestamp"):
        read_table(write_xlsx({"Data": [["Flow"], [1], [2]]}))


def test_refuses_to_choose_between_excel_sheets(write_xlsx):
    rows = [["Time", "A"], ["t1", 1]]
    with pytest.raises(ImportProblem, match="May, June"):
        read_table(write_xlsx({"May": rows, "June": rows}))


def test_refuses_an_excel_file_that_unpacks_too_large(tmp_path, monkeypatch):
    monkeypatch.setattr(read, "MAX_UNPACKED_BYTES", 1_000_000)
    path = tmp_path / "bomb.xlsx"
    with zipfile.ZipFile(path, "w", zipfile.ZIP_DEFLATED) as archive:
        archive.writestr("xl/worksheets/sheet1.xml", b"0" * 2_000_000)
    with pytest.raises(ImportProblem, match="too large"):
        read_table(path)


@pytest.mark.parametrize("name", ["big.csv", "big.xlsx"])
def test_refuses_too_many_columns_or_cells(write, write_xlsx, monkeypatch, name):
    rows = [["Time", "A", "B"], ["t1", 1, 2], ["t2", 3, 4]]
    path = write_xlsx({"Data": rows}) if name.endswith("xlsx") else write("Time,A,B\nt1,1,2\nt2,3,4\n")
    monkeypatch.setattr(read, "MAX_COLUMNS", 2)
    with pytest.raises(ImportProblem, match="columns"):
        read_table(path)
    monkeypatch.setattr(read, "MAX_COLUMNS", 3)
    monkeypatch.setattr(read, "MAX_CELLS", 5)
    with pytest.raises(ImportProblem, match="too large"):
        read_table(path)


def test_one_wide_row_does_not_hide_the_size_of_an_excel_table(write_xlsx, monkeypatch):
    """Every row is filled up to the widest one, so the table has 12 x 20 cells and not 31."""
    monkeypatch.setattr(read, "MAX_CELLS", 100)
    rows = [["Time", "A"], ["t0", *range(19)], *([f"t{row}"] for row in range(10))]
    with pytest.raises(ImportProblem, match="too large"):
        read_table(write_xlsx({"Data": rows}))


@pytest.mark.parametrize("line_end", ["\n", "\r\n", "\r"])
def test_every_line_end_counts_once_for_the_size_limit(write, monkeypatch, line_end):
    path = write(line_end.join(["Time,A", "t1,1", "t2,2", ""]))
    monkeypatch.setattr(read, "MAX_CELLS", 6)
    assert read_table(path)["A"].tolist() == ["1", "2"]
    monkeypatch.setattr(read, "MAX_CELLS", 5)
    with pytest.raises(ImportProblem, match="too large"):
        read_table(path)
