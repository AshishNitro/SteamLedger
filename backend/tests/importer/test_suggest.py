import pytest

from app.engine.meanings import MEANINGS
from app.importer.suggest import known_units, suggest


def meaning(description, name="XX-101", unit="", source="historian"):
    found = suggest(name, description, unit, source)
    return found and found.meaning


@pytest.mark.parametrize(
    ("description", "expected"),
    [
        ("Feed flow to column", "feed_flow"),
        ("Distillate flow rate", "distillate_flow"),
        ("Overhead product flow", "distillate_flow"),
        ("Bottoms product flow", "bottoms_flow"),
        ("Reflux flow", "reflux_flow"),
        ("Reboiler steam flow", "steam_flow"),
        ("Steam pressure to reboiler", "steam_pressure"),
        ("Reboiler steam temperature", "steam_temperature"),
        ("Steam condensate temperature", "condensate_temperature"),
        ("Condensate temperature after steam trap", "condensate_temperature"),
        ("Column top pressure", "column_pressure"),
        ("Column differential pressure", "column_dp"),
        ("Column pressure drop", "column_dp"),
        ("Head temperature sensor", "top_temperature"),
        ("Reboiler temperature", "bottom_temperature"),
        ("Temperature Sensor of Feed", "feed_temperature"),
    ],
)
def test_finds_the_meaning_from_the_description(description, expected):
    assert meaning(description) == expected


@pytest.mark.parametrize(
    "description",
    [
        "",
        "Feed flow setpoint",
        "Steam control valve output",
        "Reflux drum level",
        "Reflux temperature",
        "Feed preheater steam flow",
        "Tray 12 temperature",
        "Cooling water flow",
        "Feedback signal temperature",
        "Temperature Sensor in Column 1",
    ],
)
def test_says_nothing_when_the_text_is_not_clear(description):
    assert meaning(description) is None


def test_uses_the_tag_name_when_there_is_no_description():
    assert meaning("", name="STEAM_FLOW") == "steam_flow"
    assert meaning("", name="TopTemperature") == "top_temperature"
    assert meaning("", name="FI-2101.PV") is None


def test_the_unit_can_name_the_quantity_but_not_contradict_it():
    assert meaning("Reboiler steam", unit="kg/hr") == "steam_flow"
    assert meaning("Reboiler steam flow", unit="degC") is None


def test_lab_tests():
    assert meaning("", name="distillate_purity", unit="wt%", source="lab") == "distillate_purity"
    assert meaning("", name="Feed methanol", unit="wt%", source="lab") == "feed_composition"
    assert meaning("", name="Water in distillate", unit="wt%", source="lab") is None
    assert meaning("Distillate purity analyser", unit="wt%") is None


@pytest.mark.parametrize(
    ("description", "text", "unit"),
    [
        ("Feed flow", "kg/hr", "kg/h"),
        ("Feed flow", "T/H", "t/h"),
        ("Feed flow", "lbs/hr", "lb/h"),
        ("Feed flow", "klb/h", "klb/h"),
        ("Feed flow", "ton/h", None),
        ("Feed flow", "m3/h", None),
        ("Top temperature", "°C", "degC"),
        ("Top temperature", "Deg F", "degF"),
        ("Column pressure", "barg", "bar(g)"),
        ("Column pressure", "bar a", "bar"),
        ("Column pressure", "PSIG", "psi(g)"),
        ("Column pressure", "hPa", "mbar"),
        ("Column pressure drop", "mbar", "mbar"),
    ],
)
def test_reads_unit_spellings(description, text, unit):
    found = suggest("X-1", description, text, "historian")
    assert found.unit == unit
    assert unit is None or unit in MEANINGS[found.meaning].units


@pytest.mark.parametrize(
    ("text", "units"),
    [
        ("bara", ["bar"]),
        ("barg", ["bar(g)"]),
        ("bar", ["bar", "bar(g)"]),
        ("kPa", ["kPa", "kPa(g)"]),
        ("mbar", ["mbar"]),
        ("Deg C", ["degC"]),
        ("m3/h", []),
        ("", []),
    ],
)
def test_gives_every_unit_that_a_text_can_mean(text, units):
    assert known_units(text) == units


def test_wt_percent_spellings():
    assert suggest("Purity distillate", "", "% w/w", "lab").unit == "wt%"
    assert suggest("Purity distillate", "", "%", "lab").unit is None


def test_plain_bar_is_not_silently_absolute():
    assert "gauge or absolute" in suggest("PI-1", "Column pressure", "bar", "historian").reason
    assert "gauge" not in suggest("PI-1", "Column pressure", "barg", "historian").reason
    assert "gauge" not in suggest("PI-1", "Column pressure drop", "mbar", "historian").reason


def test_an_unknown_unit_is_named():
    assert "m3/h" in suggest("FI-1", "Feed flow", "m3/h", "historian").reason
