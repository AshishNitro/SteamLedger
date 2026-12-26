"""Convert plant units to the standard unit of each meaning."""

from functools import lru_cache

import numpy as np
import pint

from .meanings import MEANINGS

# Gauge pressure is relative to the surrounding air. The site's air pressure is unknown, so use the standard.
ATMOSPHERE_BAR = 1.01325

_registry = pint.UnitRegistry()
_registry.define("inch_water = 249.08891 pascal")  # conventional inch of water

_PINT_NAMES = {
    "t/h": "metric_ton / hour",
    "kg/h": "kilogram / hour",
    "kg/min": "kilogram / minute",
    "kg/s": "kilogram / second",
    "lb/h": "pound / hour",
    "klb/h": "kilopound / hour",
    "inH2O": "inch_water",
    "wt%": "percent",
    "kg/kg": "dimensionless",
    "ppm(w)": "ppm",
}


def compatible(unit: str, meaning_id: str) -> bool:
    return meaning_id in MEANINGS and unit in MEANINGS[meaning_id].units


def to_canonical(values: np.ndarray, unit: str, meaning_id: str) -> np.ndarray:
    if not compatible(unit, meaning_id):
        raise ValueError(f"The unit {unit!r} does not fit the meaning {meaning_id!r}.")
    factor, offset = _linear_conversion(unit, MEANINGS[meaning_id].unit)
    return np.asarray(values, dtype=float) * factor + offset


@lru_cache
def _linear_conversion(unit: str, target: str) -> tuple[float, float]:
    base_unit = unit.removesuffix("(g)")
    offset = _convert(0.0, base_unit, target)
    factor = _convert(1.0, base_unit, target) - offset
    if base_unit != unit:
        offset += _convert(ATMOSPHERE_BAR, "bar", target)
    return factor, offset


def _convert(value: float, unit: str, target: str) -> float:
    quantity = _registry.Quantity(value, _PINT_NAMES.get(unit, unit))
    return float(quantity.to(_PINT_NAMES.get(target, target)).magnitude)
