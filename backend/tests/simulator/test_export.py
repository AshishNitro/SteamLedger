import pandas as pd
import pytest

from app.simulator.export import write_files


@pytest.fixture(scope="module")
def files(plant, tmp_path_factory):
    paths = write_files(plant, tmp_path_factory.mktemp("export"))
    return {kind: pd.read_csv(path, dtype=str, keep_default_na=False) for kind, path in paths.items()}


def test_historian_file_repeats_the_october_hour(files):
    times = files["historian"].drop_duplicates()["timestamp"]
    assert (times == "2026-10-25 02:30:00").sum() == 2
    assert (times == "2026-10-25 03:30:00").sum() == 1


def test_historian_file_has_text_instead_of_some_numbers(files):
    cells = set(files["historian"].drop(columns="timestamp").to_numpy().ravel())
    assert {"Bad", "I/O Timeout"} <= cells
    assert not {"", "nan"} & cells


def test_historian_file_leaves_out_the_outage_and_repeats_some_rows(plant, files):
    recorded = plant.readings.notna().any(axis=1).sum()
    assert recorded < len(plant.readings)
    repeated = files["historian"].duplicated().sum()
    assert repeated > 10
    assert len(files["historian"]) == recorded + repeated


def test_values_survive_the_export(plant, files):
    first = files["historian"].iloc[0]
    assert first["timestamp"] == "2026-05-01 00:00:00"
    for tag in plant.readings:
        assert float(first[tag]) == pytest.approx(plant.readings[tag].iloc[0])


def test_other_files_have_the_agreed_columns(plant, files):
    assert list(files["lab"].columns) == ["sample_time", "result_time", "test", "value", "unit"]
    assert list(files["events"].columns) == ["type", "start", "end", "grade", "description"]
    assert list(files["tag_list"].columns) == ["tag", "description", "unit"]
    assert len(files["lab"]) == len(plant.lab)
    assert len(files["events"]) == len(plant.events)
