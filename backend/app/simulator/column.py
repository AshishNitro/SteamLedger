"""Steady state of a methanol-water column from standard unit operations methods.

Minimum reflux comes from the equilibrium pinch, minimum stages from Fenske, and the link between
reflux, stages, and purity from the Eduljee form of the Gilliland correlation. Steam follows from an
overall heat balance. Vapor load is compared with a Souders-Brown flooding limit.

Simplifications: constant molar overflow, no heat of mixing, a total condenser with reflux at its
bubble point, and a fixed methanol content in the bottoms because tray temperature is controlled.
Flows are t/h, heat duties are MJ/h. Inputs can be single numbers or NumPy arrays of equal length.
"""

import math
from dataclasses import dataclass
from functools import cache

import CoolProp.CoolProp as CP
import numpy as np

from .thermo import (
    KELVIN,
    METHANOL_MOLAR_MASS,
    WATER_MOLAR_MASS,
    bubble_point,
    mass_percent,
    mole_fraction,
)

type Values = float | np.ndarray

# Column geometry, chosen for the demo: sized for about 80 % of flooding at 12 t/h feed.
TRAYS = 30
COLUMN_DIAMETER = 1.6  # m
OPEN_AREA_SHARE = 0.88  # the downcomer takes the rest
SOUDERS_BROWN_CAPACITY = 0.07  # m/s
METHANOL_LIQUID_DENSITY = 750.0  # kg/m3 near 65 degC
GAS_CONSTANT = 8.314  # J/(mol K)

# Hydraulics, chosen for the demo. Pressure drop is liquid on the trays plus dry loss.
LIQUID_HEAD_PER_TRAY = 3.5  # mbar
DRY_LOSS_PER_TRAY_AT_FLOOD = 3.0  # mbar
FROTH_BUILDUP = 4.0  # relative pressure drop increase per unit of entrainment
ENTRAINMENT_AT_90_PCT_FLOOD = 0.05  # kg liquid per kg vapor, as a share of downflow
ENTRAINMENT_GROWTH = 12.0  # per unit of flood fraction
MINIMUM_VAPOR_LOAD = 0.45  # share of flooding that operators keep, so that trays do not weep

CONDENSATE_SUBCOOLING = 10.0  # K below saturation with healthy traps, chosen for the demo
LEAK_SHARE_THAT_WARMS_CONDENSATE = 0.03  # chosen for the demo

# Choked steam flow per orifice area and absolute pressure, from every row of the table in
# US DOE Steam Tip Sheet #1, "Inspect and Repair Steam Traps".
TRAP_LEAK_CONSTANT = 0.3823  # kg/(h mm2 bar)

# Any top composition in the dilute-water range has almost the same relative volatility.
TOP_REFERENCE_X = 0.99
PINCH_POINTS = 40
PURITY_BISECTIONS = 45
MAX_LOG_ODDS = 35.0  # ln(x / (1 - x)), far beyond any real purity
LOAD_TOLERANCE = 1e-8  # stages, and reflux ratio relative to its size
MAX_LOAD_ITERATIONS = 500


@dataclass(frozen=True)
class ColumnInputs:
    feed_t_h: Values
    feed_wt_pct: Values
    feed_temperature_c: Values
    pressure_bar: Values
    reflux_ratio: Values
    bottoms_wt_pct: Values = 0.2
    heat_loss_mj_h: Values = 150.0
    tray_efficiency: Values = 0.57
    capacity_factor: Values = 1.0  # below 1 when fouling blocks the trays
    steam_pressure_bar: Values = 4.0
    steam_temperature_c: Values = 150.0
    leaking_orifice_mm: Values = 0.0


@dataclass(frozen=True)
class ColumnState:
    distillate_t_h: Values
    bottoms_t_h: Values
    purity_wt_pct: Values
    reflux_ratio: Values  # above the input at turndown, when the minimum vapor load applies
    minimum_reflux: Values
    minimum_stages: Values
    theoretical_stages: Values
    flood_fraction: Values
    pressure_drop_mbar: Values
    top_temperature_c: Values
    bottom_temperature_c: Values
    condenser_duty_mj_h: Values
    reboiler_duty_mj_h: Values
    condensate_temperature_c: Values
    steam_t_h: Values

    @property
    def reflux_t_h(self) -> Values:
        return self.reflux_ratio * self.distillate_t_h


@cache
def _saturation_table(fluid: str) -> tuple[np.ndarray, np.ndarray, np.ndarray]:
    """Temperature in degC, with liquid and vapor enthalpy in kJ/kg."""
    celsius = np.arange(0.0, 201.0)
    liquid, vapor = (CP.PropsSI("H", "T", celsius + KELVIN, "Q", quality, fluid) / 1000 for quality in (0, 1))
    return celsius, liquid, vapor


def _liquid_enthalpy(wt_pct: Values, celsius: Values) -> Values:
    share = np.asarray(wt_pct) / 100
    methanol, water = (np.interp(celsius, *_saturation_table(fluid)[:2]) for fluid in ("Methanol", "Water"))
    return share * methanol + (1 - share) * water


def _latent_heat(wt_pct: Values, celsius: Values) -> Values:
    share = np.asarray(wt_pct) / 100
    heats = []
    for fluid in ("Methanol", "Water"):
        temperature, liquid, vapor = _saturation_table(fluid)
        heats.append(np.interp(celsius, temperature, vapor - liquid))
    return share * heats[0] + (1 - share) * heats[1]


class _Separation:
    """Equilibrium facts that depend on feed and pressure, but not on reflux."""

    def __init__(self, inputs: ColumnInputs):
        feed_x = mole_fraction(inputs.feed_wt_pct)
        boiling, feed_y = bubble_point(feed_x, inputs.pressure_bar)
        if np.any(np.asarray(inputs.feed_temperature_c) > boiling):
            raise ValueError("The feed must be liquid: its temperature is above the bubble point.")
        self._set_pinch(inputs, feed_x, feed_y, boiling)
        self._set_volatility(inputs)

    def _set_pinch(self, inputs: ColumnInputs, feed_x: Values, feed_y: Values, boiling: Values) -> None:
        subcooling = _liquid_enthalpy(inputs.feed_wt_pct, boiling) - _liquid_enthalpy(
            inputs.feed_wt_pct, inputs.feed_temperature_c
        )
        molar_mass = feed_x * METHANOL_MOLAR_MASS + (1 - feed_x) * WATER_MOLAR_MASS
        vapor_molar_mass = feed_y * METHANOL_MOLAR_MASS + (1 - feed_y) * WATER_MOLAR_MASS
        molar_latent_heat = _latent_heat(mass_percent(feed_y), boiling) * vapor_molar_mass
        q = 1 + subcooling * molar_mass / molar_latent_heat

        # Where the feed line meets the equilibrium curve. Eight steps are plenty, because q is close to 1
        # and each step leaves at most a share (q - 1) / q of the error times the slope of the curve.
        self.pinch_x = feed_x
        for _ in range(8):
            _, y = bubble_point(self.pinch_x, inputs.pressure_bar)
            self.pinch_x = (feed_x + (q - 1) * y) / q

        # Points above the feed as well, because a non-ideal curve can pinch at a tangent.
        steps = np.linspace(0, 1, PINCH_POINTS, endpoint=False)
        pinch_x = np.asarray(self.pinch_x)[..., None]
        self._x = pinch_x + (1 - pinch_x) * steps
        _, self._y = bubble_point(self._x, np.asarray(inputs.pressure_bar)[..., None])
        self._y_above_x = self._y - self._x

    def _set_volatility(self, inputs: ColumnInputs) -> None:
        self.bottoms_x = mole_fraction(inputs.bottoms_wt_pct)
        logs = []
        for x in (TOP_REFERENCE_X, self.pinch_x, self.bottoms_x):
            _, y = bubble_point(x, inputs.pressure_bar)
            logs.append(np.log(y / (1 - y) * (1 - x) / x))
        self.log_volatility = sum(logs) / len(logs)

    def minimum_reflux(self, purity_x: Values) -> Values:
        slopes = (np.asarray(purity_x)[..., None] - self._y) / self._y_above_x
        return slopes.max(axis=-1)[()]

    def minimum_stages(self, log_odds: Values) -> Values:
        """Fenske. log_odds is ln(x / (1 - x)) of the distillate."""
        return (log_odds + np.log((1 - self.bottoms_x) / self.bottoms_x)) / self.log_volatility

    def required_stages(self, log_odds: Values, reflux_ratio: Values) -> Values:
        minimum_reflux = self.minimum_reflux(_mole_fraction_from(log_odds))
        excess = np.maximum(reflux_ratio - minimum_reflux, 0) / (reflux_ratio + 1)
        extra = _gilliland(excess)
        stages = (self.minimum_stages(log_odds) + extra) / (1 - extra)
        return np.where(excess > 0, stages, np.inf)

    def log_odds_of_distillate(self, stages: Values, reflux_ratio: Values) -> Values:
        """Purest distillate that these stages and this reflux can make, by bisection."""
        shape = np.broadcast_shapes(np.shape(stages), np.shape(reflux_ratio), np.shape(self.log_volatility))
        low, high = np.zeros(shape), np.full(shape, MAX_LOG_ODDS)
        for _ in range(PURITY_BISECTIONS):
            middle = (low + high) / 2
            possible = self.required_stages(middle, reflux_ratio) <= stages
            low, high = np.where(possible, middle, low), np.where(possible, high, middle)
        return low[()]


def _gilliland(excess_reflux: Values) -> Values:
    """Eduljee: (N - Nmin) / (N + 1) from (R - Rmin) / (R + 1)."""
    return 0.75 * (1 - excess_reflux**0.5668)


def _mole_fraction_from(log_odds: Values) -> Values:
    return 1 / (1 + np.exp(-np.asarray(log_odds)))


def _stages(tray_efficiency: Values) -> Values:
    reboiler = 1
    return TRAYS * tray_efficiency + reboiler


def _flooding_vapor_flow(pressure_bar: Values, top_temperature_c: Values) -> Values:
    """Vapor flow in t/h at which clean trays flood."""
    molar_mass = METHANOL_MOLAR_MASS / 1000  # kg/mol
    density = pressure_bar * 1e5 * molar_mass / (GAS_CONSTANT * (top_temperature_c + KELVIN))
    velocity = SOUDERS_BROWN_CAPACITY * np.sqrt((METHANOL_LIQUID_DENSITY - density) / density)
    area = math.pi / 4 * COLUMN_DIAMETER**2 * OPEN_AREA_SHARE
    return velocity * density * area * 3600 / 1000


def _entrainment(flood_fraction: Values) -> Values:
    return ENTRAINMENT_AT_90_PCT_FLOOD * np.exp(ENTRAINMENT_GROWTH * (np.minimum(flood_fraction, 1.05) - 0.9))


def reflux_for_purity(inputs: ColumnInputs, purity_wt_pct: Values) -> Values:
    """Reflux ratio that makes this purity on clean trays far from flooding. Ignores inputs.reflux_ratio."""
    separation = _Separation(inputs)
    purity_x = mole_fraction(purity_wt_pct)
    stages = _stages(inputs.tray_efficiency)
    minimum_stages = separation.minimum_stages(np.log(purity_x / (1 - purity_x)))
    if np.any(minimum_stages >= stages):
        raise ValueError("The column has too few trays for this purity.")
    extra = (stages - minimum_stages) / (stages + 1)
    excess = np.maximum(1 - extra / 0.75, 0) ** (1 / 0.5668)
    return (excess + separation.minimum_reflux(purity_x)) / (1 - excess)


def trap_leak_t_h(orifice_mm: Values, steam_pressure_bar: Values) -> Values:
    """Live steam through a trap that is stuck open."""
    return TRAP_LEAK_CONSTANT * math.pi / 4 * orifice_mm**2 * steam_pressure_bar / 1000


def solve(inputs: ColumnInputs) -> ColumnState:
    separation = _Separation(inputs)
    top_temperature, _ = bubble_point(TOP_REFERENCE_X, inputs.pressure_bar)
    flooding_flow = _flooding_vapor_flow(inputs.pressure_bar, top_temperature)
    light_in_feed = inputs.feed_t_h * (inputs.feed_wt_pct - inputs.bottoms_wt_pct)

    # Purity, product flow, and vapor load depend on each other. Substitution takes a few steps in normal
    # operation and many in deep flooding, where lost purity raises the vapor load further.
    stages = _stages(inputs.tray_efficiency)
    reflux_ratio = inputs.reflux_ratio
    for _ in range(MAX_LOAD_ITERATIONS):
        log_odds = separation.log_odds_of_distillate(stages, reflux_ratio)
        purity = mass_percent(_mole_fraction_from(log_odds))
        distillate = light_in_feed / (purity - inputs.bottoms_wt_pct)
        vapor = np.maximum((inputs.reflux_ratio + 1) * distillate, MINIMUM_VAPOR_LOAD * flooding_flow)
        previous_reflux_ratio, reflux_ratio = reflux_ratio, vapor / distillate - 1
        flood_fraction = vapor / (flooding_flow * inputs.capacity_factor)
        entrainment = _entrainment(flood_fraction)
        # Colburn's correction of tray efficiency for entrained liquid.
        recycled = entrainment / (1 - entrainment)
        previous_stages = stages
        stages = _stages(inputs.tray_efficiency / (1 + inputs.tray_efficiency * recycled))
        reflux_change = np.abs(reflux_ratio / previous_reflux_ratio - 1)
        if max(np.max(reflux_change), np.max(np.abs(stages - previous_stages))) < LOAD_TOLERANCE:
            break
    else:
        raise RuntimeError("Purity and vapor load did not converge.")

    dry_loss = DRY_LOSS_PER_TRAY_AT_FLOOD * (vapor / flooding_flow) ** 2
    pressure_drop = TRAYS * (LIQUID_HEAD_PER_TRAY + dry_loss) * (1 + FROTH_BUILDUP * entrainment)
    top_temperature, _ = bubble_point(_mole_fraction_from(log_odds), inputs.pressure_bar)
    bottom_temperature, _ = bubble_point(separation.bottoms_x, inputs.pressure_bar + pressure_drop / 1000)
    bottoms = inputs.feed_t_h - distillate

    condenser_duty = vapor * _latent_heat(purity, top_temperature)
    reboiler_duty = (
        distillate * _liquid_enthalpy(purity, top_temperature)
        + bottoms * _liquid_enthalpy(inputs.bottoms_wt_pct, bottom_temperature)
        + condenser_duty
        + inputs.heat_loss_mj_h
        - inputs.feed_t_h * _liquid_enthalpy(inputs.feed_wt_pct, inputs.feed_temperature_c)
    )
    steam, condensate_temperature = _steam_side(inputs, reboiler_duty)

    return ColumnState(
        distillate_t_h=distillate,
        bottoms_t_h=bottoms,
        purity_wt_pct=purity,
        reflux_ratio=reflux_ratio,
        minimum_reflux=separation.minimum_reflux(_mole_fraction_from(log_odds)),
        minimum_stages=separation.minimum_stages(log_odds),
        theoretical_stages=stages,
        flood_fraction=flood_fraction,
        pressure_drop_mbar=pressure_drop,
        top_temperature_c=top_temperature,
        bottom_temperature_c=bottom_temperature,
        condenser_duty_mj_h=condenser_duty,
        reboiler_duty_mj_h=reboiler_duty,
        condensate_temperature_c=condensate_temperature,
        steam_t_h=steam,
    )


def _steam_side(inputs: ColumnInputs, duty: Values) -> tuple[Values, Values]:
    """Steam flow with any trap leak, and the temperature in the condensate line."""
    pressure = np.asarray(inputs.steam_pressure_bar) * 1e5
    # IF97 is the industrial water and steam formulation. It is much faster than the reference equation.
    supply = (
        CP.PropsSI("H", "P", pressure, "T", np.asarray(inputs.steam_temperature_c) + KELVIN, "IF97::Water")
        / 1000
    )
    saturation = CP.PropsSI("T", "P", pressure, "Q", 0, "IF97::Water") - KELVIN
    condensed = duty / (supply - _liquid_enthalpy(0.0, saturation - CONDENSATE_SUBCOOLING))
    leak = trap_leak_t_h(inputs.leaking_orifice_mm, inputs.steam_pressure_bar)
    subcooling = CONDENSATE_SUBCOOLING * np.exp(-leak / condensed / LEAK_SHARE_THAT_WARMS_CONDENSATE)
    return condensed + leak, saturation - subcooling
