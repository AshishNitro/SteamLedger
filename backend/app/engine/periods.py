"""Find stable periods and measure them.

Whether a moment is stable depends only on readings before it, so later data cannot change an earlier period.
The one exception is a stuck sensor: its first readings look normal until the stuck limit has passed.
"""

from dataclasses import dataclass
from enum import StrEnum

import numpy as np
import pandas as pd

from .meanings import MEANINGS, REQUIRED
from .quality import CheckedData, TagSeries
from .rules import RuleSet
from .steam import reboiler_duty
from .timeline import HOUR, MINUTE, Span, merge, nanoseconds, span_of
from .types import AnalysisInput, Basis

STABILITY_TAGS = ("feed_flow", "column_pressure", "top_temperature")
# Without smoothing, sensor noise looks like a change in operation.
SMOOTHING = pd.Timedelta("30min")
# After these events the product is different, so an older laboratory result says nothing.
RESTARTS = ("shutdown", "grade_change")
DERIVED_METRICS = ("specific_steam", "product_t", "steam_t", "balance_error_pct", "reflux_ratio", "duty_gj_h")

Metrics = dict[str, float | None]


class Cause(StrEnum):
    """Why a period has no result."""

    BAD_DATA = "bad_data"
    BALANCE = "balance"
    LITTLE_PRODUCT = "little_product"
    UNKNOWN_GRADE = "unknown_grade"
    NO_PURITY = "no_purity"
    NO_COMPOSITION = "no_composition"
    FEW_COMPARABLES = "few_comparables"


EXCLUDING_CAUSES = frozenset({Cause.BAD_DATA, Cause.BALANCE})


@dataclass(frozen=True)
class MeasuredPeriod:
    span: Span
    grade: str | None
    metrics: Metrics
    cause: Cause | None
    reason: str | None
    basis: Basis
    off_spec_share: float | None
    purity_sampled_at: int | None


@dataclass(frozen=True)
class LabSamples:
    """Results of one laboratory test. `times` is when the sample describes the column."""

    times: np.ndarray
    taken_at: np.ndarray
    values: np.ndarray

    def rows(self, start: int, stop: int) -> LabSamples:
        return LabSamples(self.times[start:stop], self.taken_at[start:stop], self.values[start:stop])


def slowest_stability_interval(tags: dict[str, TagSeries]) -> float:
    return max(tags[meaning].interval for meaning in STABILITY_TAGS if meaning in tags)


def can_judge_stability(tags: dict[str, TagSeries], rules: RuleSet) -> bool:
    """The window must hold more than its two end readings, or a change inside it stays unseen."""
    if not any(meaning in tags for meaning in STABILITY_TAGS):
        return False
    return slowest_stability_interval(tags) <= rules.window_minutes * MINUTE / 2


def without_flow(tags: dict[str, TagSeries], meaning: str, rules: RuleSet) -> list[Span]:
    """Stretches of zero flow. A shorter one is a signal dropout, by the same limit as for a gap."""
    if meaning not in tags:
        return []
    flow = tags[meaning]
    zero = flow.values == 0
    starts, weights = flow.times[zero], flow.weights[zero]
    spans = merge(list(zip(starts.tolist(), (starts + weights).astype(np.int64).tolist(), strict=True)))
    return [(start, end) for start, end in spans if end - start >= rules.gap_minutes * MINUTE]


def find_sections(
    times: np.ndarray, tags: dict[str, TagSeries], breaks: list[Span], limits: Span, rules: RuleSet
) -> list[Span]:
    """Stable sections between the breaks, after the settling time."""
    window, settle = rules.window_minutes * MINUTE, rules.settle_minutes * MINUTE
    break_starts = np.array([start for start, _ in breaks], dtype=np.int64)
    break_ends = np.array([limits[0], *(end for _, end in breaks)], dtype=np.int64)
    running_since = break_ends[np.searchsorted(break_starts, times, side="right")]

    stable = times - running_since >= window
    for meaning in STABILITY_TAGS:
        if meaning in tags:
            stable &= _change_is_small(times, tags[meaning], times < running_since, meaning, rules)

    sections: list[Span] = []
    section_end = limits[0]
    interval = np.median(np.diff(times))
    next_break = np.append(break_starts, limits[1])[np.searchsorted(break_starts, times, side="right")]
    for first, last in _runs(stable):
        stable_from = max(times[first] - window, section_end)
        # The window proves stability at its end. A period may not finish before that proof exists.
        start = max(stable_from + settle, times[first] - rules.max_period_hours * HOUR)
        section_end = min(times[last] + interval, next_break[last])
        if start < section_end:
            sections.append((int(start), int(section_end)))
    return sections


def cut(sections: list[Span], rules: RuleSet) -> tuple[list[Span], list[Span]]:
    """Cut sections into periods. Also return the pieces that are too short."""
    longest, shortest = int(rules.max_period_hours * HOUR), int(rules.min_period_hours * HOUR)
    periods, too_short = [], []
    for start, end in sections:
        while end - start >= shortest:
            periods.append((start, min(start + longest, end)))
            start = periods[-1][1]
        if start < end:
            too_short.append((start, end))
    return periods, too_short


class PeriodMeter:
    """Measures one period at a time. Masses use the mean of the good readings over the whole period."""

    def __init__(self, data: AnalysisInput, checked: CheckedData):
        self.rules, self.tags = data.rules, dict(checked.tags)
        if "steam_flow" in self.tags:
            # A running column needs steam, so a reading of zero comes from the meter and is not a good one.
            self.tags["steam_flow"] = self.tags["steam_flow"].without_zeros()
        self.initial_grade = data.initial_grade
        self.purity_limits = {grade.name: grade.min_purity for grade in data.grades}
        self.grade_changes = sorted((e for e in data.events if e.type == "grade_change"), key=lambda e: e.end)
        self.restarts = [span_of(e) for e in data.events if e.type in RESTARTS]
        self.lab = {
            meaning: _in_time_order(rows, data.lab_lag_minutes * MINUTE)
            for meaning, rows in checked.lab.groupby("meaning")
        }

    def measure(self, span: Span) -> MeasuredPeriod:
        hours = (span[1] - span[0]) / HOUR
        metrics: Metrics = dict.fromkeys([*MEANINGS, *DERIVED_METRICS])
        shares = {}
        for meaning, series in self.tags.items():
            mean, shares[meaning] = series.mean(span)
            if shares[meaning] >= self.rules.min_good_share:
                metrics[meaning] = mean
        samples = {meaning: self._valid_samples(lab, span) for meaning, lab in self.lab.items()}
        for meaning, valid in samples.items():
            if len(valid.values):
                metrics[meaning] = float(valid.values.mean())

        grade = self._grade_at(span[0])
        purity, off_spec_share, sampled_at = samples.get("distillate_purity"), None, None
        if purity is not None and len(purity.values):
            sampled_at = int(purity.taken_at[-1])
            if grade in self.purity_limits:
                off_spec_share = _off_spec_share(purity, self.purity_limits[grade], span)
        self._add_derived(metrics, hours, off_spec_share)
        cause, reason = self._find_problem(metrics, shares, hours, grade) or (None, None)
        basis: Basis = "feed" if off_spec_share == 1 else "product"
        if cause is None:
            mass = metrics["product_t"] if basis == "product" else metrics["feed_flow"] * hours
            metrics["specific_steam"] = metrics["steam_t"] / mass
        return MeasuredPeriod(span, grade, metrics, cause, reason, basis, off_spec_share, sampled_at)

    def _valid_samples(self, lab: LabSamples, span: Span) -> LabSamples:
        """The samples of this period. Without one, the last earlier sample, if it is valid for half of it."""
        first, end = np.searchsorted(lab.times, span)
        if first < end or first == 0:
            return lab.rows(first, end)
        described = lab.times[first - 1]
        interrupted = any(start < span[0] and end > described for start, end in self.restarts)
        too_old = (span[0] + span[1]) / 2 - described > self.rules.lab_validity_hours * HOUR
        return lab.rows(0, 0) if interrupted or too_old else lab.rows(first - 1, first)

    def _add_derived(self, metrics: Metrics, hours: float, off_spec_share: float | None) -> None:
        feed, distillate, bottoms = (metrics[m] for m in ("feed_flow", "distillate_flow", "bottoms_flow"))
        steam = metrics["steam_flow"]
        if None not in (feed, distillate, bottoms):
            metrics["balance_error_pct"] = (feed - distillate - bottoms) / feed * 100
        if steam is not None:
            metrics["steam_t"] = steam * hours
        if None not in (distillate, off_spec_share):
            metrics["product_t"] = distillate * hours * (1 - off_spec_share)
        if (
            None not in (metrics["reflux_flow"], distillate)
            and distillate * hours >= self.rules.min_product_t
        ):
            metrics["reflux_ratio"] = metrics["reflux_flow"] / distillate
        conditions = [metrics[m] for m in ("steam_pressure", "steam_temperature", "condensate_temperature")]
        if None not in (steam, *conditions):
            metrics["duty_gj_h"] = reboiler_duty(steam, *conditions)

    def _find_problem(
        self, metrics: Metrics, shares: dict[str, float], hours: float, grade: str | None
    ) -> tuple[Cause, str] | None:
        """The first reason, if any, that this period cannot have a specific steam value."""
        rules = self.rules
        for meaning in REQUIRED:
            if meaning in shares and shares[meaning] < rules.min_good_share:
                return Cause.BAD_DATA, (
                    f"{MEANINGS[meaning].label} has good data for {shares[meaning] * 100:.0f} % "
                    "of this period. "
                    f"The limit is {rules.min_good_share * 100:g} %."
                )
        error = metrics["balance_error_pct"]
        if error is not None and abs(error) > rules.max_balance_error_pct:
            return Cause.BALANCE, (
                f"The material balance error is {error:.1f} %. "
                f"The limit is {rules.max_balance_error_pct:g} %."
            )
        distillate, purity = metrics["distillate_flow"], metrics["distillate_purity"]
        if distillate is not None and distillate * hours < rules.min_product_t:
            return Cause.LITTLE_PRODUCT, (
                f"Only {distillate * hours:.1f} t of product. The limit is {rules.min_product_t:.1f} t."
            )
        if grade is None:
            return Cause.UNKNOWN_GRADE, "The product grade is not known."
        if grade not in self.purity_limits:
            return Cause.UNKNOWN_GRADE, f"Grade {grade} has no purity limit."
        if purity is None:
            return Cause.NO_PURITY, "No valid laboratory result for product purity in this period."
        if 0 < metrics["product_t"] < rules.min_product_t:
            return Cause.LITTLE_PRODUCT, (
                f"Only {metrics['product_t']:.1f} t of on-spec product. "
                f"The limit is {rules.min_product_t:.1f} t."
            )
        return None

    def _grade_at(self, time: int) -> str | None:
        finished = [event.grade for event in self.grade_changes if nanoseconds(event.end) <= time]
        return finished[-1] if finished else self.initial_grade


def _change_is_small(
    times: np.ndarray, series: TagSeries, in_break: np.ndarray, meaning: str, rules: RuleSet
) -> np.ndarray:
    """True where the smoothed signal stayed within its limit during the window that ends at each time."""
    signal = pd.Series(np.nan, index=pd.DatetimeIndex(times))
    signal.iloc[np.searchsorted(times, series.times)] = series.values
    signal[in_break] = np.nan
    window = (
        signal.rolling(SMOOTHING).mean().rolling(pd.Timedelta(minutes=rules.window_minutes), closed="both")
    )
    low, high = window.min().to_numpy(), window.max().to_numpy()
    if meaning == "top_temperature":
        return high - low <= rules.max_top_temperature_change
    limit_pct = rules.max_feed_change_pct if meaning == "feed_flow" else rules.max_pressure_change_pct
    middle = (high + low) / 2
    return (middle > 0) & (high - low <= limit_pct / 100 * middle)


def _runs(mask: np.ndarray) -> list[tuple[int, int]]:
    """First and last position of each run of True values."""
    changes = np.flatnonzero(np.diff(np.concatenate([[False], mask, [False]]).astype(np.int8)))
    return list(zip(changes[::2].tolist(), (changes[1::2] - 1).tolist(), strict=True))


def _in_time_order(rows: pd.DataFrame, lag: int) -> LabSamples:
    """Repeated results of one sample time count as one, with their mean."""
    values = rows.groupby("sample_time").value.mean()
    taken_at = values.index.as_unit("ns").asi8
    return LabSamples(taken_at - lag, taken_at, values.to_numpy(float))


def _off_spec_share(samples: LabSamples, limit: float, span: Span) -> float:
    """Each result stands for the time until the next sample. Product flow is steady inside a period."""
    hours_until_next = np.diff([span[0], *samples.times[1:], span[1]])
    return float(hours_until_next[samples.values < limit].sum() / (span[1] - span[0]))
