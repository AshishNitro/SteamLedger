"""Excerpts of public plant data. See fixtures/README.md for the sources."""

import hashlib
import zipfile
from pathlib import Path

import pandas as pd
import pytest

from app.importer import miniplant
from app.importer.historian import parse_historian
from app.importer.suggest import suggest
from app.importer.tag_list import parse_tag_list
from app.importer.types import ImportProblem

FIXTURES = Path(__file__).parent / "fixtures"
MINIPLANT = FIXTURES / "tum_miniplant_excerpt.csv"


@pytest.fixture
def archive(tmp_path):
    path = tmp_path / "plant.zip"
    with zipfile.ZipFile(path, "w") as target:
        target.write(MINIPLANT, miniplant.EXPERIMENT)
        target.writestr(
            miniplant.WATER_OVERVIEW,
            "SensorActuatorName,Description\nPIC101,Head Pressure Sensor\nM101,Feed Flow Rate\n"
            "T101,Temperature Sensor in Column 1\nPD101,Differential Pressure Sensor in Reboiler\n",
        )
        target.writestr(
            miniplant.BUTANOL_OVERVIEW,
            "SensorActuatorName,Description\n"
            "T101,Temperature sensor reboiler\nT114,Head temperature sensor\n",
        )
    return path


def test_miniplant_excerpt():
    result = parse_historian(MINIPLANT, "Europe/Berlin")
    report = result.report
    assert (report.rows_read, report.duplicate_rows, report.rejected_times, report.not_numeric) == (
        60,
        0,
        0,
        0,
    )
    assert report.interval_seconds == 30
    assert not {"AV101", "TH101_Start", "T_ERROR_0"} & set(report.tags)
    feed = result.readings.query("tag == 'M101'")["value"]
    assert len(feed) == 60
    assert feed.min() < -50, "a tank refill gives a negative feed flow, and the import must not hide it"


def test_tower_excerpt():
    result = parse_historian(FIXTURES / "openmv_tower_excerpt.csv", "UTC")
    assert result.report.rows_read == 30
    assert len(result.report.tags) == 27
    first = result.readings.query("tag == 'Temp1'").iloc[0]
    assert (first["ts"], first["value"]) == (pd.Timestamp("2000-08-21", tz="UTC"), 139.9857)


def test_values_without_a_time_column_are_refused():
    with pytest.raises(ImportProblem, match="only the column Flow.* time column.*Timestamp"):
        parse_historian(FIXTURES / "openmv_distillate_flow_excerpt.csv", "UTC")


def test_convert_gives_files_that_the_importer_reads(archive, tmp_path):
    files = miniplant.convert(archive, tmp_path)
    readings = parse_historian(files["historian"], "Europe/Berlin")
    rows = {row.name: row for row in parse_tag_list(files["tag_list"]).rows}
    assert set(readings.report.tags) == set(rows)
    assert (rows["M101"].description, rows["M101"].unit) == ("Feed Flow Rate", "kg/h")
    assert (rows["PIC101"].description, rows["PIC101"].unit) == ("Head Pressure Sensor", "mbar")
    assert (rows["T101"].description, rows["T101"].unit) == ("Temperature sensor reboiler", "degC")
    assert (rows["PDIC101"].description, rows["PDIC101"].unit) == (
        "Differential Pressure Sensor in Reboiler",
        "",
    )
    assert suggest("T114", rows["T114"].description, "degC", "historian").meaning == "top_temperature"


@pytest.fixture
def source(tmp_path, monkeypatch):
    path = tmp_path / "source.zip"
    path.write_bytes(b"plant data")
    monkeypatch.setattr(miniplant, "URL", path.as_uri())
    monkeypatch.setattr(miniplant, "SIZE", 10)
    monkeypatch.setattr(miniplant, "SHA256", hashlib.sha256(b"plant data").hexdigest())
    return path


def test_download_returns_the_published_file(source, tmp_path):
    assert miniplant.download(tmp_path).read_bytes() == b"plant data"


@pytest.mark.parametrize("content", [b"other data", b"plant data and more"])
def test_download_refuses_changed_content(source, tmp_path, content):
    source.write_bytes(content)
    with pytest.raises(ImportProblem, match="does not match"):
        miniplant.download(tmp_path)
    assert list(tmp_path.iterdir()) == [source]
