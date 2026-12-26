"""Group high periods into deviations and describe what else was different."""

import math
from dataclasses import dataclass

import numpy as np
import pandas as pd

from .baseline import SPELL
from .meanings import MEANINGS
from .rules import RuleSet
from .types import Basis, Deviation, Direction, Level, Period, Signal

# No plant sensor resolves better than 0.1 % of its value.
# Without this limit, a very steady history makes a tiny change look strong.
SMALLEST_RELATIVE_SPREAD = 0.001

# Evidence is strong at this many half ranges from the median. In simulated normal operation, one of the four
# measurements goes that far on 5 % of the days, and leaves its range on 16 % of them.
STRONG_EVIDENCE = 1.5

# A lasting increase is judged over this many spells. Each spell counts as one independent value, so the mean
# of n spells has a range that is narrower by the square root of n.
LASTING_SPELLS = 2

CONDITIONS = ("feed_flow", "column_pressure", "feed_composition", "distillate_purity")


# Label and unit of the values that the engine calculates. MEANINGS has those of the measured ones.
CALCULATED = {"reflux_ratio": ("Reflux ratio", ""), "duty_gj_h": ("Reboiler duty", "GJ/h")}


@dataclass(frozen=True)
class _Evidence:
    explains: Direction | None = None  # the direction that needs more steam, if there is only one
    check: str = ""


EVIDENCE = {
    "reflux_ratio": _Evidence(
        "higher", "Reflux may be contributing. Compare the reflux setting with the purity that is needed."
    ),
    "feed_temperature": _Evidence(
        "lower",
        "Feed temperature may be contributing. Check the feed preheater and its operating conditions.",
    ),
    "condensate_temperature": _Evidence("higher", "Possible steam loss. Check the steam traps."),
    "column_dp": _Evidence(
        "higher", "Column hydraulics may be contributing. Check the pressure drop at this feed and reflux."
    ),
    "top_temperature": _Evidence(),
    "bottom_temperature": _Evidence(),
}
CONFIRM_OFF_SPEC = "The product is off-spec. Confirm the result with a new sample."
NOTHING_ELSE_CHANGED = (
    "No other measurement explains the increase. Check the steam meter, then look for possible losses."
)


def group(
    periods: list[Period], rules: RuleSet, purity_limits: dict[str, float], steam_cost_per_t: float | None
) -> list[Deviation]:
    raised = {
        "product": _high(periods, "product") | _in_lasting_increase(periods, rules),
        "feed": _high(periods, "feed"),
    }
    runs = [run for numbers in raised.values() for run in _runs(periods, numbers, rules)]
    worth_showing = [
        run
        for run in sorted(runs, key=lambda run: run[0].index)
        if len(run) >= rules.min_high_periods and _increase_pct(run) >= rules.watch_increase_pct
    ]
    return [
        _describe(number, run, periods, rules, purity_limits, steam_cost_per_t)
        for number, run in enumerate(worth_showing)
    ]


def _high(periods: list[Period], basis: Basis) -> set[int]:
    return {p.index for p in periods if p.status == "high" and p.basis == basis}


def _in_lasting_increase(periods: list[Period], rules: RuleSet) -> set[int]:
    """Periods of an increase that single periods cannot show, but that is clear over several days."""
    compared = [p for p in periods if p.expected is not None and p.basis == "product"]
    spell = pd.Timedelta(SPELL, "ns")
    found: set[int] = set()
    first = 0
    for last, period in enumerate(compared):
        begin = period.end - LASTING_SPELLS * spell
        while compared[first].start < begin:
            first += 1
        window = compared[first : last + 1]
        hours_by_spell = np.zeros(LASTING_SPELLS)
        for p in window:
            hours_by_spell[(p.start - begin) // spell] += _hours(p)
        if hours_by_spell.min() < spell / pd.Timedelta("1h") / 2:
            continue
        range_pct = (period.expected_high / period.expected - 1) * 100 / math.sqrt(LASTING_SPELLS)
        if _increase_pct(window) > max(range_pct, rules.watch_increase_pct):
            found |= {p.index for p in _part_above(window, rules.watch_increase_pct)}
    return found


def _part_above(window: list[Period], limit_pct: float) -> list[Period]:
    """The stretch with the largest sum above the limit. It leaves out normal days at both ends."""
    total = np.concatenate([[0], np.cumsum([_increase_pct([p]) - limit_pct for p in window])])
    end = int(np.argmax(total - np.minimum.accumulate(total)))
    start = int(np.argmin(total[: end + 1]))
    return window[start:end]


def _increase_pct(run: list[Period]) -> float:
    """Steam of all periods together, compared with what was expected for the same mass."""
    steam = [p.metrics["steam_t"] for p in run]
    expected = [p.metrics["steam_t"] * p.expected / p.metrics["specific_steam"] for p in run]
    return (math.fsum(steam) / math.fsum(expected) - 1) * 100


def _runs(periods: list[Period], raised: set[int], rules: RuleSet) -> list[list[Period]]:
    """Raised periods in a row, of one grade. Steam that is back to normal ends the run on both bases."""
    longest_gap = pd.Timedelta(hours=rules.merge_gap_hours)
    runs: list[list[Period]] = []
    run_is_open = False
    for period in periods:
        if period.index in raised:
            previous = runs[-1][-1] if run_is_open else None
            if previous and previous.grade == period.grade and period.start - previous.end <= longest_gap:
                runs[-1].append(period)
            else:
                runs.append([period])
            run_is_open = True
        elif period.status in ("normal", "low"):
            run_is_open = False
    return runs


def _describe(
    number: int,
    run: list[Period],
    periods: list[Period],
    rules: RuleSet,
    purity_limits: dict[str, float],
    steam_cost_per_t: float | None,
) -> Deviation:
    basis, grade = run[0].basis, run[0].grade
    actual = np.array([p.metrics["specific_steam"] for p in run])
    mass = np.array([p.metrics["steam_t"] for p in run]) / actual
    expected = np.array([p.expected for p in run])
    expected_low = np.array([p.expected_low for p in run])
    expected_high = np.array([p.expected_high for p in run])

    def excess_over(limit: np.ndarray) -> float:
        return float(np.sum((actual - limit) * mass))

    def per_tonne(values: np.ndarray) -> float:
        return float(np.average(values, weights=mass))

    excess_pct = _increase_pct(run)
    excess = excess_over(expected)
    comparables = sorted({c for p in run for c in p.comparables})
    conditions, signals = _compare_measurements(run, [periods[c] for c in comparables], rules)
    supporting = [s for s in signals if _explains_more_steam(s.meaning, s.direction)]
    strong = [s for s in supporting if _strength(s) >= STRONG_EVIDENCE]
    level, level_reason = _level(excess_pct, strong, rules)
    if all(p.status != "high" for p in run):
        level_reason += " It is too small to see in one period, but it lasts."
    checks = [EVIDENCE[s.meaning].check for s in supporting] or [NOTHING_ELSE_CHANGED]
    distillate = [p.metrics["distillate_flow"] * _hours(p) for p in run]
    return Deviation(
        index=number,
        kind="high_steam" if basis == "product" else "off_spec_steam",
        level=level,
        level_reason=level_reason,
        basis=basis,
        off_spec_share=float(np.average([p.off_spec_share for p in run], weights=distillate)),
        purity=float(np.average([p.metrics["distillate_purity"] for p in run], weights=distillate)),
        purity_limit=purity_limits[grade],
        purity_sampled_at=max(p.purity_sampled_at for p in run),
        checks=tuple(checks if basis == "product" else [CONFIRM_OFF_SPEC, *checks]),
        start=run[0].start,
        end=run[-1].end,
        grade=grade,
        periods=tuple(p.index for p in run),
        comparables=tuple(comparables),
        hours=sum(_hours(p) for p in run),
        specific_steam=per_tonne(actual),
        expected=per_tonne(expected),
        expected_low=per_tonne(expected_low),
        expected_high=per_tonne(expected_high),
        excess_pct=excess_pct,
        excess_steam_t=excess,
        excess_steam_low_t=excess_over(expected_high),
        excess_steam_high_t=excess_over(expected_low),
        estimated_value=None if steam_cost_per_t is None else excess * steam_cost_per_t,
        conditions=conditions,
        signals=signals,
    )


def _level(excess_pct: float, strong: list[Signal], rules: RuleSet) -> tuple[Level, str]:
    increase, limit = f"Steam is {excess_pct:.1f} % higher.", f"{rules.investigate_increase_pct:g} %"
    if excess_pct >= rules.investigate_increase_pct:
        return "investigate", f"{increase} The investigate limit is {limit}."
    if not strong:
        return "watch", f"{increase} That is below the investigate limit of {limit}."
    names = ", ".join(signal.label.lower() for signal in strong)
    return "investigate", (
        f"{increase} That is below the investigate limit of {limit}, "
        f"but other measurements support it: {names}."
    )


def _compare_measurements(
    run: list[Period], history: list[Period], rules: RuleSet
) -> tuple[tuple[Signal, ...], tuple[Signal, ...]]:
    """The conditions used for matching, and the evidence with the strongest first."""
    conditions = [_signal(metric, run, history, rules) for metric in CONDITIONS]
    evidence = [_signal(metric, run, history, rules) for metric in EVIDENCE]
    strongest_first = sorted(
        (s for s in evidence if s), key=lambda s: (s.direction == "similar", -_strength(s))
    )
    # Duty repeats the steam flow. It must not hide independent evidence, so it is always last.
    duty = _signal("duty_gj_h", run, history, rules)
    return tuple(s for s in conditions if s), tuple(s for s in [*strongest_first, duty] if s)


def _strength(signal: Signal) -> float:
    """Distance from the median of the comparable periods, in half ranges."""
    half_range = (signal.comparable_high - signal.comparable_low) / 2
    half_range = max(half_range, SMALLEST_RELATIVE_SPREAD * abs(signal.comparable_median))
    return abs(signal.actual - signal.comparable_median) / half_range if half_range else math.inf


def _signal(metric: str, run: list[Period], history: list[Period], rules: RuleSet) -> Signal | None:
    """None when there are too few values to compare."""
    measured = [p for p in run if p.metrics[metric] is not None]
    values = [p.metrics[metric] for p in history if p.metrics[metric] is not None]
    if not measured or len(values) < rules.min_comparables:
        return None
    actual = float(np.average([p.metrics[metric] for p in measured], weights=[_hours(p) for p in measured]))
    low, median, high = (float(v) for v in np.percentile(values, [5, 50, 95]))
    direction: Direction = "higher" if actual > high else "lower" if actual < low else "similar"

    label, unit = CALCULATED.get(metric) or (MEANINGS[metric].label, MEANINGS[metric].unit)
    if direction == "similar":
        text = f"{label} is similar to comparable periods."
    else:
        difference = f"{_rounded(abs(actual - median))} {unit}".strip()
        text = f"{label} is {difference} {direction} than in comparable periods.{_comment(metric, direction)}"
    return Signal(metric, label, unit, actual, median, low, high, direction, text)


def _comment(metric: str, direction: Direction) -> str:
    if metric == "duty_gj_h":
        return " Duty is calculated from steam flow, so it rises with steam use."
    if _explains_more_steam(metric, direction):
        return " This may be contributing to the higher steam use."
    return ""


def _explains_more_steam(metric: str, direction: Direction) -> bool:
    return metric in EVIDENCE and direction == EVIDENCE[metric].explains


def _hours(period: Period) -> float:
    return (period.end - period.start) / pd.Timedelta("1h")


def _rounded(value: float) -> str:
    decimals = 0 if value >= 100 else 1 if value >= 10 else 2
    return f"{value:.{decimals}f}"
