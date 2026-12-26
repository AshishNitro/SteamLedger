"""Reboiler duty from steam properties."""

from CoolProp import PQ_INPUTS, PT_INPUTS, QT_INPUTS, AbstractState

CRITICAL_PRESSURE_BAR = 220.64
TRIPLE_POINT_BAR = 0.00612
KELVIN = 273.15
# Plant pressure and temperature sensors rarely agree with the steam table more closely than this.
SENSOR_TOLERANCE_K = 3.0


def reboiler_duty(steam_t_h: float, pressure_bar: float, steam_c: float, condensate_c: float) -> float | None:
    """Heat released by the steam in GJ/h, or None when the conditions cannot be steam and its condensate."""
    if not TRIPLE_POINT_BAR < pressure_bar < CRITICAL_PRESSURE_BAR:
        return None
    pressure_pa = pressure_bar * 1e5
    water = AbstractState("HEOS", "Water")
    water.update(PQ_INPUTS, pressure_pa, 1)  # saturated steam
    saturation_c = water.T() - KELVIN
    if steam_c < saturation_c - SENSOR_TOLERANCE_K or condensate_c > saturation_c + SENSOR_TOLERANCE_K:
        return None

    if steam_c > saturation_c + SENSOR_TOLERANCE_K:
        water.update(PT_INPUTS, pressure_pa, steam_c + KELVIN)  # superheated steam
    steam_j_kg = water.hmass()
    water.update(QT_INPUTS, 0, condensate_c + KELVIN)
    return steam_t_h * (steam_j_kg - water.hmass()) / 1e6
