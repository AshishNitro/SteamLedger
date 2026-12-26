"""Half a year of data from a simulated methanol recovery column.

The column model gives the true steady state for every hour. Dynamics, measurement errors, and data
faults come on top. Numbers in this file describe a plausible plant and are chosen for the demo.
"""

from dataclasses import dataclass

import numpy as np
import pandas as pd

from app.engine.types import Grade, Interval

from . import sensors
from .column import ColumnInputs, ColumnState, reflux_for_purity, solve
from .schedule import (
    EXCESS_REFLUX,
    FLOODING,
    HIGH_GRADE,
    PREHEATER_FOULING,
    PREHEATER_RECOVERY,
    STANDARD_GRADE,
    TIMEZONE,
    TRAP_LEAK,
    WEAK_FEED,
    Problem,
    Schedule,
    build_schedule,
)
from .types import PlantedProblem, SimulatedColumn, SimulatedPlant

STANDARD_ATMOSPHERE = 1.01325  # bar

COLUMN = SimulatedColumn(
    name="T-2100 Methanol recovery",
    product="Methanol",
    timezone=TIMEZONE,
    grades=(Grade(STANDARD_GRADE, 99.5), Grade(HIGH_GRADE, 99.85)),
    initial_grade=STANDARD_GRADE,
    lab_lag_minutes=20,
    steam_cost_per_t=34.0,
    currency="EUR",
)
PURITY_TARGETS = {STANDARD_GRADE: 99.68, HIGH_GRADE: 99.905}  # wt%, a little above each limit

CAMPAIGN_FEEDS = (8.3, 9.2, 10.0, 10.8, 11.6)  # t/h
# Trays flood at a high load. At a low load the minimum vapor flow would hide the effect of a weak feed.
FEED_DURING = {FLOODING: 10.8, WEAK_FEED: 10.0}  # t/h
FEED_RAMP = 0.5  # t/h per hour
NORMAL_AMBIENT = 17.0  # degC
HEAT_LOSS_COEFFICIENT = 2.1  # MJ/(h K)
MEAN_COLUMN_TEMPERATURE = 85.0  # degC
RAIN_HEAT_LOSS_FACTOR = 1.5
OPERATOR_TOLERANCE = 0.025  # laboratory results make operators correct a larger reflux error
FLOODING_REFLUX_RESPONSE = 0.13  # operators add reflux when purity falls
FLOODING_ONSET_HOURS = 8.0
DISTILLATE_METER_DRIFT = -0.10
STEAM_METER_SPAN = 8000.0  # kg/h
HARD_TO_FIND_BELOW = 3.0  # % more steam, set by the process engineer


@dataclass(frozen=True)
class Tag:
    name: str
    description: str
    unit: str
    meaning: str
    decimals: int


TAGS = (
    Tag("FI-2101.PV", "Feed flow to column T-2100", "t/h", "feed_flow", 3),
    Tag("FI-2102.PV", "Distillate product flow to tank", "kg/h", "distillate_flow", 1),
    Tag("FI-2103.PV", "Bottoms flow to water treatment", "kg/h", "bottoms_flow", 1),
    Tag("FIC-2104.PV", "Reflux flow", "kg/h", "reflux_flow", 1),
    Tag("PIC-2105.PV", "Column top pressure", "bar(g)", "column_pressure", 4),
    Tag("PDI-2106.PV", "Column differential pressure", "mbar", "column_dp", 1),
    Tag("TI-2107.PV", "Column top temperature", "degC", "top_temperature", 2),
    Tag("TI-2108.PV", "Column bottom temperature", "degC", "bottom_temperature", 2),
    Tag("TI-2109.PV", "Feed temperature after preheater", "degC", "feed_temperature", 2),
    Tag("FI-2110.PV", "Steam flow to reboiler E-2102", "kg/h", "steam_flow", 1),
    Tag("PI-2111.PV", "Steam pressure at reboiler", "bar(g)", "steam_pressure", 3),
    Tag("TI-2112.PV", "Steam temperature at reboiler", "degC", "steam_temperature", 2),
    Tag("TI-2113.PV", "Condensate temperature after steam trap", "degC", "condensate_temperature", 2),
)
PURITY_TEST, FEED_TEST = "Methanol in distillate", "Methanol in feed"
LAB_MAPPING = {PURITY_TEST: ("distillate_purity", "wt%"), FEED_TEST: ("feed_composition", "wt%")}


def simulate(seed: int = 1) -> SimulatedPlant:
    rng = np.random.default_rng(seed)
    schedule = build_schedule(rng)
    conditions = _operating_conditions(rng, schedule)
    inputs = _with_problems(conditions, schedule.problems)
    actual = solve(inputs)
    undisturbed = solve(_inputs(conditions))

    truth = _with_dynamics(conditions["ambient_c"], inputs, actual, schedule)
    readings = _measure(rng, truth, schedule)
    _add_data_faults(rng, readings, schedule)
    return SimulatedPlant(
        column=COLUMN,
        readings=readings,
        lab=_sample(rng, truth, schedule),
        events=schedule.events,
        tag_list=pd.DataFrame(
            {
                "tag": [t.name for t in TAGS],
                "description": [t.description for t in TAGS],
                "unit": [t.unit for t in TAGS],
            }
        ),
        mapping={t.name: (t.meaning, t.unit) for t in TAGS} | LAB_MAPPING,
        answer_key=_answer_key(schedule, conditions.index, actual, undisturbed),
    )


def _operating_conditions(rng: np.random.Generator, schedule: Schedule) -> pd.DataFrame:
    """Hourly conditions without any problem."""
    hours = pd.date_range(schedule.index[0], schedule.index[-1] + pd.Timedelta(hours=1), freq="h")
    size = len(hours)
    local = hours.tz_convert(TIMEZONE)
    midsummer_day, warmest_hour = 201, 15
    ambient = (
        NORMAL_AMBIENT
        + 6 * np.cos(2 * np.pi * (local.day_of_year.to_numpy() - midsummer_day) / 365)
        + 5 * np.cos(2 * np.pi * (local.hour.to_numpy() - warmest_hour) / 24)
        + sensors.slow_drift(rng, size, 3, hours=48)
    )
    raining = sensors.slow_drift(rng, size, 1, hours=10) > 1.2
    heat_loss = HEAT_LOSS_COEFFICIENT * (MEAN_COLUMN_TEMPERATURE - ambient)

    conditions = pd.DataFrame(
        {
            "ambient_c": ambient,
            "feed_t_h": _campaign_feed(rng, hours, schedule)
            * (1 + sensors.slow_drift(rng, size, 0.005, hours=4)),
            "feed_wt_pct": np.clip(40 + sensors.slow_drift(rng, size, 1.9, hours=96), 35, 45),
            "feed_temperature_c": 66
            + 0.15 * (ambient - NORMAL_AMBIENT)
            + sensors.slow_drift(rng, size, 1.8, hours=60),
            "pressure_bar": 1.08
            + 0.0008 * (ambient - NORMAL_AMBIENT)
            + sensors.slow_drift(rng, size, 0.005, hours=40),
            "heat_loss_mj_h": np.where(raining, RAIN_HEAT_LOSS_FACTOR, 1) * heat_loss,
            "tray_efficiency": 0.57 * (1 + sensors.slow_drift(rng, size, 0.012, hours=150)),
            "steam_pressure_bar": 4.0 + sensors.slow_drift(rng, size, 0.04, hours=30),
            "steam_temperature_c": 152 + sensors.slow_drift(rng, size, 1.5, hours=30),
        },
        index=hours,
    )
    conditions["reflux_ratio"] = _operator_reflux(rng, conditions, schedule)
    return conditions


def _campaign_feed(rng: np.random.Generator, hours: pd.DatetimeIndex, schedule: Schedule) -> np.ndarray:
    target = np.empty(len(hours))
    position = 0
    while position < len(hours):
        length = int(rng.integers(36, 144))
        target[position : position + length] = rng.choice(CAMPAIGN_FEEDS) + rng.normal(0, 0.08)
        position += length
    approach = pd.Timedelta(hours=12)
    for problem in schedule.problems:
        if problem.kind in FEED_DURING:
            start, end = problem.window.start - approach, problem.window.end + approach
            target[(hours >= start) & (hours <= end)] = FEED_DURING[problem.kind]

    feed = target.copy()
    for hour in range(1, len(feed)):
        feed[hour] = feed[hour - 1] + np.clip(target[hour] - feed[hour - 1], -FEED_RAMP, FEED_RAMP)
    return feed


def _grades(hours: pd.DatetimeIndex, schedule: Schedule) -> pd.Series:
    grades = pd.Series(COLUMN.initial_grade, index=hours)
    for change in schedule.grade_changes:
        grades[change.start :] = change.grade
    return grades


def _operator_reflux(rng: np.random.Generator, conditions: pd.DataFrame, schedule: Schedule) -> pd.Series:
    """Operators follow the reflux that the target purity needs, with delay and personal habits."""
    target = _grades(conditions.index, schedule).map(PURITY_TARGETS)
    needed = pd.Series(
        reflux_for_purity(_inputs(conditions, reflux_ratio=0.0), target.to_numpy()), index=conditions.index
    )
    shift_hours = 8
    shifts = len(conditions) // shift_hours + 1
    habit = np.repeat(rng.normal(0, 0.015, shifts), shift_hours)[: len(conditions)]
    trend = sensors.slow_drift(rng, len(conditions), 0.02, hours=100)
    deviation = np.clip(habit + trend, -OPERATOR_TOLERANCE, OPERATOR_TOLERANCE)
    return needed.ewm(halflife=1.5).mean() * (1 + deviation)


def _inputs(conditions: pd.DataFrame, **changes: np.ndarray | float) -> ColumnInputs:
    columns = {name: conditions[name].to_numpy() for name in conditions if name != "ambient_c"}
    return ColumnInputs(**columns | changes)


def _with_problems(conditions: pd.DataFrame, problems: tuple[Problem, ...]) -> ColumnInputs:
    reflux = conditions["reflux_ratio"].to_numpy(copy=True)
    feed_temperature = conditions["feed_temperature_c"].to_numpy(copy=True)
    composition = conditions["feed_wt_pct"].to_numpy(copy=True)
    capacity = np.ones(len(conditions))
    orifice = np.zeros(len(conditions))
    for problem in problems:
        start, end = problem.window.start, problem.window.end
        active = (conditions.index >= start) & (conditions.index <= end)
        elapsed = (conditions.index[active] - start) / pd.Timedelta(hours=1)
        if problem.kind == EXCESS_REFLUX:
            reflux[active] *= 1 + problem.size
        elif problem.kind == TRAP_LEAK:
            orifice[active] = problem.size
        elif problem.kind == PREHEATER_FOULING:
            feed_temperature[active] -= problem.size * _fouling(elapsed)
        elif problem.kind == WEAK_FEED:
            composition[active] -= problem.size
        elif problem.kind == FLOODING:
            onset = np.minimum(elapsed / FLOODING_ONSET_HOURS, 1)
            reflux[active] *= 1 + FLOODING_REFLUX_RESPONSE * onset
            clean_trays = solve(_inputs(conditions[active], reflux_ratio=reflux[active]))
            fouled_capacity = np.median(clean_trays.flood_fraction) / problem.size
            capacity[active] = 1 - (1 - fouled_capacity) * onset
    return _inputs(
        conditions,
        reflux_ratio=reflux,
        feed_temperature_c=feed_temperature,
        feed_wt_pct=composition,
        capacity_factor=capacity,
        leaking_orifice_mm=orifice,
    )


def _fouling(elapsed_hours: pd.Index) -> np.ndarray:
    """Share of the final fouling. It levels off as in the Kern-Seaton model, then cleaning removes it."""
    total = elapsed_hours[-1]
    recovery_starts = total - PREHEATER_RECOVERY / pd.Timedelta(hours=1)
    time_constant = recovery_starts / 2
    build_up = (1 - np.exp(-elapsed_hours / time_constant)) / (1 - np.exp(-recovery_starts / time_constant))
    recovery = np.interp(elapsed_hours, [recovery_starts, total], [1, 0])
    return np.minimum(build_up, recovery)


def _with_dynamics(
    hourly_ambient: pd.Series, inputs: ColumnInputs, state: ColumnState, schedule: Schedule
) -> pd.DataFrame:
    """True values every five minutes, with delays, shutdowns, and start-ups."""
    hours = hourly_ambient.index
    seconds, hourly_seconds = ((index - hours[0]).total_seconds() for index in (schedule.index, hours))

    def follow(hourly: np.ndarray, minutes: float) -> np.ndarray:
        return sensors.lag(np.interp(seconds, hourly_seconds, hourly), minutes)

    feed_on, steam_on, product_on = _shutdown_profiles(schedule)
    warm = sensors.lag((steam_on > 0).astype(float), 90)
    ambient = follow(hourly_ambient.to_numpy(), 10)

    def temperature(hourly: np.ndarray) -> np.ndarray:
        return ambient + (follow(hourly, 10) - ambient) * warm

    return pd.DataFrame(
        {
            "feed_flow": follow(inputs.feed_t_h, 5) * feed_on,
            "distillate_flow": follow(state.distillate_t_h, 20) * product_on,
            "bottoms_flow": follow(state.bottoms_t_h, 20) * product_on,
            "reflux_flow": follow(state.reflux_t_h, 5) * steam_on,
            "column_pressure": STANDARD_ATMOSPHERE
            + (follow(inputs.pressure_bar, 10) - STANDARD_ATMOSPHERE) * warm,
            "column_dp": follow(state.pressure_drop_mbar, 10) * steam_on,
            "top_temperature": temperature(state.top_temperature_c),
            "bottom_temperature": temperature(state.bottom_temperature_c),
            "feed_temperature": temperature(inputs.feed_temperature_c),
            "steam_flow": follow(state.steam_t_h, 15) * steam_on,
            "steam_pressure": follow(inputs.steam_pressure_bar, 5),
            "steam_temperature": follow(inputs.steam_temperature_c, 5),
            "condensate_temperature": temperature(state.condensate_temperature_c),
            "distillate_purity": follow(state.purity_wt_pct, 20),
            "feed_composition": follow(inputs.feed_wt_pct, 5),
        },
        index=schedule.index,
    )


def _shutdown_profiles(schedule: Schedule) -> tuple[np.ndarray, np.ndarray, np.ndarray]:
    """Share of normal feed, steam, and product flow. Start-up boils at total reflux before feed returns.

    Feed and products settle after the logged end of the shutdown, as they do in a real plant.
    """
    hours = (schedule.index - schedule.index[0]) / pd.Timedelta(hours=1)
    feed, steam, product = (np.ones(len(hours)) for _ in range(3))
    for shutdown in schedule.shutdowns:
        start, end = (
            (time - schedule.index[0]) / pd.Timedelta(hours=1) for time in (shutdown.start, shutdown.end)
        )
        feed *= np.interp(hours, [start, start + 2, end - 4, end + 1], [1, 0, 0, 1])
        steam *= np.interp(
            hours, [start, start + 2.5, end - 10, end - 9, end - 4, end + 1], [1, 0, 0, 0.55, 0.55, 1]
        )
        product *= np.interp(hours, [start, start + 2, end - 3, end + 2.5], [1, 0, 0, 1])
    return feed, steam, product


def _measure(rng: np.random.Generator, truth: pd.DataFrame, schedule: Schedule) -> pd.DataFrame:
    """Sensor values in plant units."""

    def flow(meaning: str, drift: float = 0.005) -> np.ndarray:
        return sensors.flow_meter(rng, truth[meaning].to_numpy(), drift)

    def analog(meaning: str, noise: float) -> np.ndarray:
        return truth[meaning].to_numpy() + rng.normal(0, noise, len(truth))

    drift = schedule.distillate_meter_drift
    hours_of_drift = (schedule.index - drift.start) / pd.Timedelta(hours=1)
    drifting = (schedule.index >= drift.start) & (schedule.index <= drift.end)
    meter_error = np.where(drifting, DISTILLATE_METER_DRIFT * np.clip(hours_of_drift / 24, 0, 1), 0)

    kg_per_t = 1000
    values = {
        "feed_flow": flow("feed_flow"),
        "distillate_flow": flow("distillate_flow") * (1 + meter_error) * kg_per_t,
        "bottoms_flow": flow("bottoms_flow") * kg_per_t,
        "reflux_flow": flow("reflux_flow") * kg_per_t,
        "column_pressure": analog("column_pressure", 0.0008) - STANDARD_ATMOSPHERE,
        "column_dp": analog("column_dp", 0.8),
        "top_temperature": analog("top_temperature", 0.06),
        "bottom_temperature": analog("bottom_temperature", 0.08),
        "feed_temperature": analog("feed_temperature", 0.1),
        "steam_flow": flow("steam_flow", drift=0.01) * kg_per_t,
        "steam_pressure": analog("steam_pressure", 0.01) - STANDARD_ATMOSPHERE,
        "steam_temperature": analog("steam_temperature", 0.15),
        "condensate_temperature": analog("condensate_temperature", 0.2),
    }
    return pd.DataFrame(
        {tag.name: values[tag.meaning].round(tag.decimals) for tag in TAGS}, index=schedule.index
    )


def _add_data_faults(rng: np.random.Generator, readings: pd.DataFrame, schedule: Schedule) -> None:
    def rows(window: Interval) -> np.ndarray:
        return (readings.index >= window.start) & (readings.index < window.end)

    calibrating = rows(schedule.steam_meter_calibration)
    test_points = np.linspace(0, STEAM_METER_SPAN, 5)
    readings.loc[calibrating, "FI-2110.PV"] = np.repeat(test_points, calibrating.sum() // 5 + 1)[
        : calibrating.sum()
    ]

    stuck = rows(schedule.stuck_sensor)
    readings.loc[stuck, "FI-2110.PV"] = readings.loc[stuck, "FI-2110.PV"].iloc[0]

    for tag, wrong_value in (
        ("TI-2109.PV", sensors.OPEN_THERMOCOUPLE),
        ("FI-2110.PV", sensors.TRANSMITTER_FAULT),
    ):
        for position in rng.integers(0, len(readings) - 6, 5):
            length = int(rng.integers(2, 6))
            readings.iloc[position : position + length, readings.columns.get_loc(tag)] = wrong_value

    lost_values = 80
    for row, column in zip(
        rng.integers(0, len(readings), lost_values), rng.integers(0, len(TAGS), lost_values), strict=True
    ):
        readings.iat[row, column] = np.nan

    readings.loc[rows(schedule.historian_outage)] = np.nan


def _sample(rng: np.random.Generator, truth: pd.DataFrame, schedule: Schedule) -> pd.DataFrame:
    """Laboratory results. A sample shows the column as it was one lag earlier."""
    minutes = np.arange(120, len(truth) * 5 - 60, 360)
    minutes = minutes + rng.integers(-25, 26, len(minutes))
    sample_times = schedule.index[0] + pd.to_timedelta(minutes, unit="min")
    stopped = np.zeros(len(sample_times), dtype=bool)
    for shutdown in schedule.shutdowns:
        stopped |= (sample_times >= shutdown.start) & (sample_times <= shutdown.end)
    sample_times = sample_times[~stopped]

    in_column = truth.index.get_indexer(
        sample_times - pd.Timedelta(minutes=COLUMN.lab_lag_minutes), method="nearest"
    )
    tests = []
    for test, meaning, noise, decimals in (
        (PURITY_TEST, "distillate_purity", 0.008, 3),
        (FEED_TEST, "feed_composition", 0.3, 2),
    ):
        true_value = truth[meaning].to_numpy()[in_column]
        value = np.minimum(true_value + rng.normal(0, noise, len(sample_times)), 100).round(decimals)
        waiting = pd.to_timedelta(rng.integers(90, 240, len(sample_times)), unit="min")
        tests.append(
            pd.DataFrame(
                {
                    "test": test,
                    "unit": "wt%",
                    "sample_time": sample_times,
                    "result_time": sample_times + waiting,
                    "value": value,
                }
            )
        )
    return pd.concat(tests).sort_values(["sample_time", "test"], ignore_index=True)


def _answer_key(
    schedule: Schedule, hours: pd.DatetimeIndex, actual: ColumnState, undisturbed: ColumnState
) -> tuple[PlantedProblem, ...]:
    limits = _grades(hours, schedule).map({grade.name: grade.min_purity for grade in COLUMN.grades})
    below_limit = actual.purity_wt_pct < limits.to_numpy()
    key = []
    for problem in schedule.problems:
        active = (hours >= problem.window.start) & (hours <= problem.window.end)
        steam, normal_steam = actual.steam_t_h[active].sum(), undisturbed.steam_t_h[active].sum()
        increase = round(100 * float(steam / normal_steam - 1), 2)
        key.append(
            PlantedProblem(
                kind=problem.kind,
                start=problem.window.start,
                end=problem.window.end,
                steam_increase_pct=increase,
                hard=increase < HARD_TO_FIND_BELOW,
                off_spec=bool(below_limit[active].mean() > 0.5),
            )
        )
    return tuple(key)
