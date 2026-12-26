import numpy as np
import pytest

from app.engine.meanings import MEANINGS
from app.engine.units import compatible, to_canonical


@pytest.mark.parametrize(
    ("value", "unit", "meaning", "expected"),
    [
        (1000, "kg/h", "feed_flow", 1.0),
        (2204.6226, "lb/h", "feed_flow", 1.0),
        (2.2046226, "klb/h", "steam_flow", 1.0),
        (1, "kg/s", "steam_flow", 3.6),
        (50, "kg/min", "steam_flow", 3.0),
        (212, "degF", "top_temperature", 100.0),
        (373.15, "K", "top_temperature", 100.0),
        (0, "bar(g)", "column_pressure", 1.01325),
        (0, "psi(g)", "column_pressure", 1.01325),
        (14.503774, "psi(g)", "column_pressure", 2.01325),
        (100, "kPa(g)", "column_pressure", 2.01325),
        (760, "mmHg", "column_pressure", 1.01325),
        (0.5, "MPa", "steam_pressure", 5.0),
        (978.0, "mbar", "column_pressure", 0.978),
        (1, "inH2O", "column_dp", 2.49089),
        (1, "psi", "column_dp", 68.94757),
        (0.4, "kg/kg", "feed_composition", 40.0),
        (5000, "ppm(w)", "feed_composition", 0.5),
    ],
)
def test_known_conversions(value, unit, meaning, expected):
    assert to_canonical(np.array([value], dtype=float), unit, meaning)[0] == pytest.approx(expected, rel=1e-5)


@pytest.mark.parametrize(("meaning", "unit"), [(m.id, u) for m in MEANINGS.values() for u in m.units])
def test_every_listed_unit_converts(meaning, unit):
    result = to_canonical(np.array([1.0, 2.0]), unit, meaning)
    assert np.isfinite(result).all()
    assert result[1] > result[0]


def test_missing_values_stay_missing():
    result = to_canonical(np.array([np.nan, 1000.0]), "kg/h", "feed_flow")
    assert np.isnan(result[0])
    assert result[1] == pytest.approx(1.0)


@pytest.mark.parametrize(
    ("unit", "meaning"),
    [
        ("m3/h", "feed_flow"),
        ("bar(g)", "column_dp"),
        ("degC", "feed_flow"),
        ("", "feed_flow"),
        ("t/h", "viscosity"),
    ],
)
def test_units_that_do_not_fit_are_refused(unit, meaning):
    assert not compatible(unit, meaning)
    with pytest.raises(ValueError, match="does not fit"):
        to_canonical(np.array([1.0]), unit, meaning)
