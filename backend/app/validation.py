"""Check the engine against simulated half years with planted problems.

    python -m app.validation --seeds 1-12

The simulator knows the true steam increase, so this counts what the engine finds, misses, and flags wrongly.
It also compares the median baseline with two regression models, as section 8 of the PRD asks.
"""

import argparse
from collections.abc import Callable, Collection, Iterable
from concurrent.futures import ProcessPoolExecutor
from dataclasses import dataclass

import numpy as np
import pandas as pd
from sklearn import config_context
from sklearn.base import RegressorMixin
from sklearn.compose import make_column_transformer
from sklearn.ensemble import GradientBoostingRegressor
from sklearn.linear_model import RidgeCV
from sklearn.pipeline import make_pipeline
from sklearn.preprocessing import OneHotEncoder, StandardScaler

from app.engine.pipeline import analyze
from app.engine.rules import RuleSet
from app.engine.types import AnalysisInput, Deviation, Level, Period
from app.engine.units import to_canonical
from app.simulator.plant import simulate
from app.simulator.types import PlantedProblem, SimulatedPlant

MOST_PROCESSES = 3  # leaves memory and processors for other work on the same computer
DAYS_PER_MONTH = 30.4
LARGE, MEDIUM, HARD = "6 % or more", "3 to 6 %", "hard, below 3 %"
LARGE_FROM_PCT = 6

MEDIAN = "median of comparable periods"
# The same conditions that the median baseline matches on. Reflux, boilup, duty, and steam repeat the answer.
# Feed temperature would hide a fouled preheater.
NUMBER_INPUTS = ["feed_flow", "column_pressure", "feed_composition"]
# The median baseline uses everything up to each period. Rare training would put the models at a disadvantage.
RETRAIN_EVERY = pd.Timedelta(days=1)


def _regression(model: RegressorMixin) -> RegressorMixin:
    inputs = make_column_transformer(
        (StandardScaler(), NUMBER_INPUTS), (OneHotEncoder(handle_unknown="ignore"), ["grade"])
    )
    return make_pipeline(inputs, model)


MODELS: dict[str, Callable[[], RegressorMixin]] = {
    "ridge regression": lambda: _regression(RidgeCV(alphas=np.logspace(-3, 3, 13))),
    "gradient-boosted trees": lambda: _regression(GradientBoostingRegressor(random_state=0)),
}


@dataclass(frozen=True)
class Case:
    """One planted steam problem and what the engine made of it."""

    kind: str
    band: str
    level: Level | None  # None when it was missed
    start_error_h: float | None  # positive when the deviation starts late
    end_error_h: float | None  # positive when it ends late
    true_excess_t: float
    found_excess_t: float


@dataclass(frozen=True)
class SeedResult:
    seed: int
    months: float
    cases: tuple[Case, ...]
    investigate_items: int
    watch_items: int
    off_spec_warnings: int
    false_investigate: int
    false_watch: int
    normal_hours: float
    false_hours: float
    model_errors: dict[str, np.ndarray]  # absolute errors in %, on the same periods for every model


def validate_seed(seed: int) -> SeedResult:
    plant = simulate(seed=seed)
    data = _analysis_input(plant)
    result = analyze(data)
    problems = _steam_problems(plant.answer_key)
    levels = {d.index: d.level for d in result.deviations}
    normal_hours, false_hours = hours_in_normal_time(result.periods, levels, problems)

    evaluated = {
        p.index
        for p in result.periods
        if p.expected is not None and p.off_spec_share == 0 and not _overlapping(p, plant.answer_key)
    }
    median_errors = [
        abs(p.metrics["specific_steam"] / p.expected - 1) * 100
        for p in result.periods
        if p.index in evaluated
    ]
    return SeedResult(
        seed=seed,
        months=(data.readings.index[-1] - data.readings.index[0]) / pd.Timedelta(days=DAYS_PER_MONTH),
        cases=tuple(judge(problem, result.deviations, data.readings) for problem in problems),
        investigate_items=result.summary.deviations,
        watch_items=result.summary.watch_items,
        off_spec_warnings=result.summary.off_spec_warnings,
        false_investigate=count_false(result.deviations, plant.answer_key, "investigate"),
        false_watch=count_false(result.deviations, plant.answer_key, "watch"),
        normal_hours=normal_hours,
        false_hours=false_hours,
        model_errors={MEDIAN: np.array(median_errors)}
        | {name: errors_on_later_data(model(), result.periods, evaluated) for name, model in MODELS.items()},
    )


def _analysis_input(plant: SimulatedPlant) -> AnalysisInput:
    readings = {
        meaning: to_canonical(plant.readings[tag].to_numpy(float), unit, meaning)
        for tag, (meaning, unit) in plant.mapping.items()
        if tag in plant.readings
    }
    results = []
    for test, rows in plant.lab.groupby("test"):
        meaning, unit = plant.mapping[test]
        value = to_canonical(rows.value.to_numpy(float), unit, meaning)
        results.append(pd.DataFrame({"meaning": meaning, "sample_time": rows.sample_time, "value": value}))
    return AnalysisInput(
        readings=pd.DataFrame(readings, index=plant.readings.index),
        lab=pd.concat(results, ignore_index=True),
        events=plant.events,
        grades=plant.column.grades,
        initial_grade=plant.column.initial_grade,
        rules=RuleSet(),
        tags={meaning: tag for tag, (meaning, _) in plant.mapping.items()},
        lab_lag_minutes=plant.column.lab_lag_minutes,
        steam_cost_per_t=plant.column.steam_cost_per_t,
    )


def _steam_problems(problems: Iterable[PlantedProblem]) -> list[PlantedProblem]:
    """A weak feed puts the product off-spec but needs no extra steam, so there is nothing to find."""
    return [problem for problem in problems if problem.kind != "weak_feed"]


def _overlapping[T: (PlantedProblem, Deviation)](
    item: Period | Deviation | PlantedProblem, others: Iterable[T]
) -> list[T]:
    return [other for other in others if item.start < other.end and item.end > other.start]


def judge(problem: PlantedProblem, deviations: Iterable[Deviation], readings: pd.DataFrame) -> Case:
    hits = _overlapping(problem, deviations)
    levels = {d.level for d in hits}
    in_problem = readings.steam_flow[problem.start : problem.end]
    steam_t = in_problem.mean() * ((problem.end - problem.start) / pd.Timedelta("1h"))
    increase = problem.steam_increase_pct
    begin = _visible_from(problem, readings.feed_temperature)
    return Case(
        kind=problem.kind,
        band=HARD if problem.hard else LARGE if increase >= LARGE_FROM_PCT else MEDIUM,
        level="investigate" if "investigate" in levels else "watch" if levels else None,
        start_error_h=(min(d.start for d in hits) - begin) / pd.Timedelta("1h") if hits else None,
        end_error_h=(max(d.end for d in hits) - problem.end) / pd.Timedelta("1h") if hits else None,
        true_excess_t=steam_t * increase / (100 + increase),
        found_excess_t=sum(d.excess_steam_t for d in hits),
    )


def _visible_from(problem: PlantedProblem, feed_temperature: pd.Series) -> pd.Timestamp:
    """The first day on which the true increase passes the watch limit, or the start if no day does.

    Fouling builds up over weeks, and the answer key has only its mean increase. The extra steam replaces the
    lost feed temperature, so the increase of a day is the mean increase x its loss / the mean loss. The loss
    is measured against the week before, so natural drift of the feed temperature makes it a day or so wrong.
    """
    if problem.kind != "preheater_fouling":
        return problem.start
    before = feed_temperature[problem.start - pd.Timedelta(days=7) : problem.start].mean()
    lost = before - feed_temperature[problem.start : problem.end].resample("24h", origin=problem.start).mean()
    increase = problem.steam_increase_pct * lost / lost.mean()
    return increase.index[int(np.argmax(increase >= RuleSet().watch_increase_pct))]


def count_false(deviations: Iterable[Deviation], problems: Iterable[PlantedProblem], level: Level) -> int:
    steam_problems = _steam_problems(problems)
    return sum(d.level == level and not _overlapping(d, steam_problems) for d in deviations)


def hours_in_normal_time(
    periods: Iterable[Period], levels: dict[int, Level], problems: list[PlantedProblem]
) -> tuple[float, float]:
    """Compared hours outside the planted problems, and how many of them are in an item to investigate."""
    normal = [p for p in periods if p.expected is not None and not _overlapping(p, problems)]
    false = [p for p in normal if levels.get(p.deviation) == "investigate"]
    return tuple(sum((p.end - p.start) / pd.Timedelta("1h") for p in group) for group in (normal, false))


def errors_on_later_data(
    model: RegressorMixin, periods: Iterable[Period], evaluated: Collection[int]
) -> np.ndarray:
    """Train on everything before a day, predict that day, and move on.

    A model learns from the same periods as the median baseline: fully on-spec and not flagged at the time.
    """
    known = [p for p in periods if p.metrics["specific_steam"] is not None and p.off_spec_share == 0]
    table = pd.DataFrame([{name: p.metrics[name] for name in NUMBER_INPUTS} for p in known])
    table["grade"] = [p.grade for p in known]
    complete = table.notna().all(axis=1).to_numpy()
    learnable = complete & np.array([p.status not in ("high", "excluded") for p in known])
    to_predict = np.array([p.index in evaluated for p in known])
    steam = np.log([p.metrics["specific_steam"] for p in known])
    starts = pd.DatetimeIndex([p.start for p in known])
    day = (starts - starts[0]) // RETRAIN_EVERY

    errors = []
    # Scikit-learn checks the settings of every single tree. They are the same each time.
    with config_context(skip_parameter_validation=True):
        for number in np.unique(day[to_predict]):
            now, earlier = to_predict & (day == number), learnable & (day < number)
            model.fit(table[earlier], steam[earlier])
            errors.append(np.abs(np.exp(steam[now] - model.predict(table[now])) - 1) * 100)
    return np.concatenate(errors)


def describe(results: list[SeedResult]) -> str:
    cases = [case for result in results for case in result.cases]
    months = sum(r.months for r in results)
    false_items = sum(r.false_investigate for r in results)
    lines = [
        "This is simulated data. It does not prove accuracy on a real column.",
        "",
        _table_by_seed(results),
        "",
        f"False items to investigate per six months: {6 * false_items / months:.2f}",
        f"Watch items per month: {sum(r.watch_items for r in results) / months:.2f}",
        "",
        *(_describe_band(band, [c for c in cases if c.band == band]) for band in (LARGE, MEDIUM, HARD)),
        "",
        "Error on later normal periods, median and 95th percentile:",
        *(_describe_model(name, results) for name in results[0].model_errors),
    ]
    return "\n".join(lines)


def _table_by_seed(results: list[SeedResult]) -> str:
    def found(result: SeedResult, band: str, levels: Collection[str]) -> str:
        in_band = [c for c in result.cases if c.band == band]
        return f"{sum(c.level in levels for c in in_band)}/{len(in_band)}"

    either = ("investigate", "watch")
    rows = [
        {
            "seed": r.seed,
            "6 %+ investigate": found(r, LARGE, ["investigate"]),
            "6 %+ any": found(r, LARGE, either),
            "3-6 % investigate": found(r, MEDIUM, ["investigate"]),
            "3-6 % any": found(r, MEDIUM, either),
            "hard any": found(r, HARD, either),
            "investigate": r.investigate_items,
            "false": r.false_investigate,
            "watch": r.watch_items,
            "false watch": r.false_watch,
            "off-spec warnings": r.off_spec_warnings,
            "false hours %": f"{100 * r.false_hours / r.normal_hours:.2f}",
        }
        for r in results
    ]
    return pd.DataFrame(rows).to_string(index=False)


def _describe_band(band: str, cases: list[Case]) -> str:
    hits = [c for c in cases if c.level]
    text = (
        f"{band}: found {len(hits)} of {len(cases)}, "
        f"{sum(c.level == 'investigate' for c in cases)} to investigate."
    )
    if not hits:
        return text
    ratio = sum(c.found_excess_t for c in hits) / sum(c.true_excess_t for c in hits)
    return (
        f"{text} Start {_describe_error([c.start_error_h for c in hits])}, "
        f"end {_describe_error([c.end_error_h for c in hits])}. "
        f"Excess steam of the found cases: {100 * ratio:.0f} % of the truth."
    )


def _describe_error(hours: list[float]) -> str:
    return f"{np.median(hours):+.0f} h (80 % within {np.percentile(np.abs(hours), 80):.0f} h)"


def _describe_model(name: str, results: list[SeedResult]) -> str:
    errors = np.concatenate([r.model_errors[name] for r in results])
    return (
        f"  {name}: {np.median(errors):.2f} % and {np.percentile(errors, 95):.2f} % ({len(errors)} periods)"
    )


def read_seeds(text: str) -> list[int]:
    seeds = []
    for part in text.split(","):
        first, _, last = part.partition("-")
        seeds += range(int(first), int(last or first) + 1)
    return seeds


def main() -> None:
    parser = argparse.ArgumentParser(prog="python -m app.validation", description="Check the engine.")
    parser.add_argument("--seeds", type=read_seeds, default="1-12", help="for example 1-12 or 3,5")
    seeds = parser.parse_args().seeds
    with ProcessPoolExecutor(min(MOST_PROCESSES, len(seeds))) as pool:
        print(describe(list(pool.map(validate_seed, seeds))))


if __name__ == "__main__":
    main()
