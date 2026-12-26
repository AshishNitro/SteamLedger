"""Read a CSV, text, or Excel file as a table of text. Later steps decide what the text means."""

import codecs
import csv
import io
import re
import zipfile
from collections import Counter
from datetime import date, datetime, time, timedelta
from itertools import islice
from pathlib import Path
from xml.etree.ElementTree import ParseError

import openpyxl
import pandas as pd
from openpyxl.utils.exceptions import InvalidFileException

from .types import ImportProblem

# Limits for a worker with 1 GB of memory. Measured peaks of a complete import, on 25 December 2026:
# - Six months of 40 tags every 5 minutes: 560 MB as .xlsx (93 MB unpacked), 480 MB as a wide CSV, and
#   920 MB as a CSV with one row per value (8.4 million cells). The limits still allow all three.
# - The worst .xlsx content, very small cells: 780 MB for 88 MB unpacked.
# - 10 million cells or 190 million characters: more than 1 GB.
MAX_COLUMNS = 1_000
MAX_CELLS = 9_000_000
MAX_UNPACKED_BYTES = 110_000_000
MAX_CHARACTERS = 100_000_000

SAMPLE_ROWS = 200
ZIP_MARK = b"PK\x03\x04"
OLD_EXCEL_MARK = b"\xd0\xcf\x11\xe0"
OLD_EXCEL = (
    "This is an older Excel format or a file with a password. Save it as .xlsx or CSV without a password."
)
DATE = re.compile(r"\d{1,4}[-/.]\d{1,2}[-/.]\d{1,4}")

Rows = list[tuple[int, list[str]]]  # row number in the file, and its cells


def read_table(path: Path) -> pd.DataFrame:
    """Return the cells as stripped text. The index holds the row numbers of the file."""
    readers = {".csv": _read_text, ".txt": _read_text, ".xlsx": _read_excel}
    reader = readers.get(path.suffix.lower())
    if reader is None:
        raise ImportProblem("Use a .csv, .txt, or .xlsx file.")
    header, body = reader(path)
    body = body.fillna("").apply(lambda column: column.str.strip())
    body = body[(body != "").any(axis=1)]
    if body.empty:
        raise ImportProblem("The file has no rows under the header.")
    return _name_columns(body, [name.strip() for name in header])


def _name_columns(body: pd.DataFrame, header: list[str]) -> pd.DataFrame:
    for position, name in enumerate(header):
        if not name and (body[position] != "").any():
            raise ImportProblem(
                f"Column {position + 1} has values but no name. Add its name to the header row."
            )
    repeated = [name for name, times in Counter(filter(None, header)).items() if times > 1]
    if repeated:
        raise ImportProblem(f"The file has two columns named {repeated[0]}. Give each column its own name.")
    named = body[[position for position, name in enumerate(header) if name]]
    return named.set_axis([name for name in header if name], axis=1)


def _read_text(path: Path) -> tuple[list[str], pd.DataFrame]:
    text = _decode(path.read_bytes())
    if not text.strip():
        raise ImportProblem("The file is empty.")
    delimiter, rows = _split_sample(text)
    width = _usual_width(rows)
    lines = text.count("\n") + text.count("\r") - text.count("\r\n")
    _check_size(columns=width, cells=width * lines)
    header_line, header = _find_header(rows, width)
    try:
        body = pd.read_csv(
            io.StringIO(text),
            sep=delimiter,
            header=None,
            names=range(width),
            skiprows=header_line,
            dtype=str,
            keep_default_na=False,
            skip_blank_lines=False,
            index_col=False,
        )
    except pd.errors.EmptyDataError:
        return header, pd.DataFrame(columns=range(width), dtype=str)
    except pd.errors.ParserError as error:
        raise _explain(error) from error
    body.index += header_line + 1
    return header, body


def _decode(raw: bytes) -> str:
    if raw.startswith(ZIP_MARK):
        raise ImportProblem("This file has Excel content. Change its ending to .xlsx and upload it again.")
    if raw.startswith(OLD_EXCEL_MARK):
        raise ImportProblem(OLD_EXCEL)
    for encoding in _likely_encodings(raw):
        try:
            text = raw.decode(encoding)
        except UnicodeDecodeError:
            continue
        if "\0" not in text:
            return text
    raise ImportProblem("This is not a text file. Export the data again as CSV or .xlsx.")


def _likely_encodings(raw: bytes) -> list[str]:
    if raw.startswith((codecs.BOM_UTF16_LE, codecs.BOM_UTF16_BE)):
        return ["utf-16"]
    # Western text in UTF-16 has a zero in every second byte.
    start = raw[:400]
    if start[1::2].count(0) > len(start) / 4:
        return ["utf-16-le"]
    if start[0::2].count(0) > len(start) / 4:
        return ["utf-16-be"]
    return ["utf-8-sig", "cp1252"]


def _split_sample(text: str) -> tuple[str, Rows]:
    # Comma comes last: a file with ; or tabs can also have a decimal comma in every value.
    for delimiter in "\t;,":
        reader = csv.reader(io.StringIO(text, newline=""), delimiter=delimiter)
        try:
            rows = [
                (reader.line_num, cells)
                for cells in islice(reader, SAMPLE_ROWS)
                if any(map(str.strip, cells))
            ]
        except csv.Error as error:
            raise ImportProblem("The file cannot be read as a table. Export it again as CSV.") from error
        if not rows:
            raise ImportProblem("The file is empty.")
        width = _usual_width(rows)
        if width > 1 and sum(len(cells) == width for _, cells in rows) >= len(rows) / 2:
            return delimiter, rows
    raise _one_column(rows)


def _one_column(rows: Rows) -> ImportProblem:
    name = rows[0][1][0].strip()[:60]
    return ImportProblem(
        f"The file has only the column {name}. Values need a time column too: add one named Timestamp. "
        "If the file has more columns, separate them with a comma, a semicolon, or a tab."
    )


def _usual_width(rows: Rows) -> int:
    return Counter(len(cells) for _, cells in rows).most_common(1)[0][0]


def _find_header(rows: Rows, width: int) -> tuple[int, list[str]]:
    """The header is the first full row. Title lines above it fill only a cell or two."""
    above: list[str] = []
    for number, cells in rows:
        filled = [cell for cell in cells if cell.strip()]
        if len(cells) == width and len(filled) >= max(2, width / 2):
            if not DATE.match(filled[0]):
                return number, cells
            if len(above) > 1:
                raise ImportProblem(
                    f"The header has {len(above)} columns but the rows have {width}. If the values use "
                    "decimal commas, export the file with semicolons between the columns."
                )
            break
        above = filled
    raise ImportProblem("The file has no header row. Add a first row with the column names.")


def _explain(error: pd.errors.ParserError) -> ImportProblem:
    found = re.search(r"in line (\d+), saw", str(error))
    if found:
        return ImportProblem(
            f"Row {found[1]} has more columns than the header. Correct this row, or export again."
        )
    return ImportProblem("The file cannot be read as a table. Check for a quotation mark that is not closed.")


def _read_excel(path: Path) -> tuple[list[str], pd.DataFrame]:
    with path.open("rb") as file:
        start = file.read(4)
    if not start:
        raise ImportProblem("The file is empty.")
    if start == OLD_EXCEL_MARK:
        raise ImportProblem(OLD_EXCEL)
    try:
        sheets = _sheets_with_data(path)
    except (zipfile.BadZipFile, InvalidFileException, KeyError, ParseError) as error:
        raise ImportProblem(
            "This is not a valid .xlsx file. Open it in Excel and save it again, or export CSV."
        ) from error
    if not sheets:
        raise ImportProblem("The file is empty.")
    if len(sheets) > 1:
        raise ImportProblem(
            f"Several sheets have data: {', '.join(sheets)}. Save the sheet you need as its own file."
        )

    (rows,) = sheets.values()
    width = max(len(cells) for _, cells in rows)
    if width < 2:
        raise _one_column(rows)
    rows = [(number, cells + [""] * (width - len(cells))) for number, cells in rows]
    header_row, header = _find_header(rows, width)
    body = {number: cells for number, cells in rows if number > header_row}
    return header, pd.DataFrame.from_dict(body, orient="index", columns=range(width), dtype=str)


def _sheets_with_data(path: Path) -> dict[str, Rows]:
    with zipfile.ZipFile(path) as archive:
        if sum(entry.file_size for entry in archive.infolist()) > MAX_UNPACKED_BYTES:
            raise ImportProblem("The Excel file is too large after unpacking. Split it, or export CSV.")
    book = openpyxl.load_workbook(path, read_only=True, data_only=True)
    try:
        return {sheet.title: rows for sheet in book.worksheets if (rows := _sheet_rows(sheet))}
    finally:
        book.close()


def _sheet_rows(sheet) -> Rows:
    # Some exporters store a wrong sheet size, and openpyxl would stop reading there.
    sheet.reset_dimensions()
    rows = []
    width = characters = 0
    for number, values in enumerate(sheet.iter_rows(values_only=True), start=1):
        cells = [_cell_text(value) for value in values]
        while cells and not cells[-1].strip():
            cells.pop()
        if cells:
            # The table fills every row up to the widest one, so one wide row makes all of them wide.
            width = max(width, len(cells))
            _check_size(columns=width, cells=width * (len(rows) + 1))
            # Excel stores a repeated string once, so a small file can hold a very large table.
            characters += sum(map(len, cells))
            if characters > MAX_CHARACTERS:
                raise ImportProblem("The file is too large. Split it into shorter time ranges.")
            rows.append((number, cells))
    return rows


def _cell_text(value: object) -> str:
    if value is None:
        return ""
    if isinstance(value, bool):
        return str(value).upper()
    if isinstance(value, datetime):
        # Excel stores times as fractions of a day, so they can be a few microseconds off.
        return (value + timedelta(microseconds=500)).isoformat(timespec="milliseconds").removesuffix(".000")
    if isinstance(value, date | time):
        return value.isoformat()
    return str(value)


def _check_size(columns: int, cells: int) -> None:
    if columns > MAX_COLUMNS:
        raise ImportProblem(f"The file has more than {MAX_COLUMNS:,} columns. Export only the tags you need.")
    if cells > MAX_CELLS:
        raise ImportProblem("The file is too large. Split it into shorter time ranges.")
