"""When things happen in the simulated half year: problems, stops, grade changes, and data faults.

The calendar gives every event a slot, so events do not hide each other. The seed moves each event
inside its slot and sets its size. All slots and sizes are chosen for the demo.
"""

from dataclasses import dataclass

import numpy as np
import pandas as pd

from app.engine.types import Event, Interval

TIMEZONE = "Europe/Berlin"
STANDARD_GRADE, HIGH_GRADE = "Standard", "High purity"
INTERVAL = pd.Timedelta(minutes=5)

EXCESS_REFLUX, TRAP_LEAK = "excess_reflux", "trap_leak"
PREHEATER_FOULING, FLOODING = "preheater_fouling", "flooding"
WEAK_FEED = "weak_feed"

PREHEATER_CLEANING = pd.Timedelta(hours=4)
PREHEATER_RECOVERY = pd.Timedelta(days=1)


@dataclass(frozen=True)
class Problem:
    """The unit of size depends on the kind.

    Excess reflux: relative increase. Trap leak: open orifice in mm. Preheater fouling: lost feed
    temperature in K just before cleaning. Flooding: vapor load as a share of the load that floods the
    fouled trays. Weak feed: lost methanol in wt%, unknown to the operators, so purity falls.
    """

    kind: str
    window: Interval
    size: float
    repair: Event | None = None  # what the plant logs afterwards


@dataclass(frozen=True)
class Schedule:
    index: pd.DatetimeIndex
    problems: tuple[Problem, ...]
    shutdowns: tuple[Interval, ...]
    grade_changes: tuple[Event, ...]
    steam_meter_calibration: Interval
    stuck_sensor: Interval
    historian_outage: Interval
    distillate_meter_drift: Interval

    @property
    def events(self) -> tuple[Event, ...]:
        """The plant's log. It never mentions a problem, except through the repair that ends it."""
        calibration = self.steam_meter_calibration
        events = [
            *(Event("shutdown", w.start, w.end, description="Planned shutdown") for w in self.shutdowns),
            *self.grade_changes,
            Event("calibration", calibration.start, calibration.end, description="Steam meter calibration"),
            *(problem.repair for problem in self.problems if problem.repair),
        ]
        return tuple(sorted(events, key=lambda event: event.start))


def build_schedule(rng: np.random.Generator) -> Schedule:
    first = pd.Timestamp("2026-05-01", tz=TIMEZONE)
    last = pd.Timestamp("2026-11-01", tz=TIMEZONE)
    index = pd.date_range(first, last, freq=INTERVAL, inclusive="left").tz_convert("UTC")

    def window(
        earliest_day: float, latest_day: float, shortest_hours: float, longest_hours: float
    ) -> Interval:
        start = index[0] + pd.Timedelta(days=rng.uniform(earliest_day, latest_day))
        length = pd.Timedelta(hours=rng.uniform(shortest_hours, longest_hours))
        return Interval(start.round(INTERVAL), (start + length).round(INTERVAL))

    def grade_change(day: float, grade: str) -> Event:
        change = window(day, day + 1, 5, 9)
        return Event("grade_change", change.start, change.end, grade=grade, description=f"Change to {grade}")

    def trap_leak(leaking: Interval, orifice_mm: float) -> Problem:
        repair_time = pd.Timedelta(hours=3)
        repair = Event(
            "maintenance", leaking.end - repair_time, leaking.end, description="Reboiler steam trap replaced"
        )
        return Problem(TRAP_LEAK, leaking, orifice_mm, repair)

    def preheater_fouling(build_up: Interval, lost_kelvin: float) -> Problem:
        cleaned = build_up.end + PREHEATER_CLEANING
        repair = Event("maintenance", build_up.end, cleaned, description="Feed preheater cleaned")
        return Problem(
            PREHEATER_FOULING, Interval(build_up.start, cleaned + PREHEATER_RECOVERY), lost_kelvin, repair
        )

    return Schedule(
        index=index,
        grade_changes=(
            grade_change(19, HIGH_GRADE),
            grade_change(30, STANDARD_GRADE),
            grade_change(110, HIGH_GRADE),
            grade_change(116.5, STANDARD_GRADE),
            grade_change(149, HIGH_GRADE),
            grade_change(176, STANDARD_GRADE),
        ),
        problems=(
            trap_leak(window(43, 45, 120, 180), rng.uniform(15.0, 17.0)),
            Problem(WEAK_FEED, window(57.5, 58.5, 16, 22), rng.uniform(8.0, 9.0)),
            trap_leak(window(64, 66, 150, 280), rng.uniform(12.2, 12.8)),
            preheater_fouling(window(82.5, 84, 15 * 24, 24 * 24), rng.uniform(19, 23)),
            Problem(FLOODING, window(126.5, 128, 60, 90), rng.uniform(1.06, 1.07)),
            Problem(TRAP_LEAK, window(137, 139, 140, 190), rng.uniform(9.0, 9.8)),
            Problem(EXCESS_REFLUX, window(163, 166, 100, 150), rng.uniform(0.14, 0.20)),
        ),
        shutdowns=(window(10, 11, 30, 44), window(118, 119, 50, 72)),
        steam_meter_calibration=window(61, 62, 3, 4),
        stuck_sensor=window(39, 40, 11, 18),
        historian_outage=window(54.5, 55.5, 5, 9),
        distillate_meter_drift=window(34, 35, 80, 100),
    )
