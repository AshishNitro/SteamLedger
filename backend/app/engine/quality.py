"""Find missing, stuck, and impossible readings. Bad readings are left out and never replaced."""

from dataclasses import dataclass

import numpy as np
import pandas as pd

from .meanings import MASS_FLOW, MEANINGS, Meaning
from .rules import RuleSet
from .timeline import HOUR, MINUTE, Span, hours, span_of, timestamp
from .types import AnalysisInput, IssueKind, QualityIssue, TagHealth

# A step up to this many intervals is uneven sampling. A longer step is missing data.
LONGEST_STEP = 1.5
# Two or three equal readings in slow data can be chance.
FEWEST_STUCK_READINGS = 4
# A faulty sensor often flickers. Bad readings closer than this belong to one fault.
SAME_FAULT = HOUR
# A process value cannot reach this multiple of its normal level and return within one reading.
SPIKE_RATIO = 3
# One pass over all readings gives every running median in about the time of this many single medians.
MANY_MEDIANS = 200


@dataclass(frozen=True)
class TagSeries:
    """The good readings of one tag. Each weight is the time that a reading represents."""

    times: np.ndarray
    values: np.ndarray
    weights: np.ndarray
    interval: float

    def without_zeros(self) -> TagSeries:
        rows = self.values != 0
        return TagSeries(self.times[rows], self.values[rows], self.weights[rows], self.interval)

    def mean(self, span: Span) -> tuple[float | None, float]:
        """Mean value, and the share of the span that has good readings."""
        rows = slice(*np.searchsorted(self.times, span))
        weights = self.weights[rows]
        if len(weights) == 0:
            return None, 0.0
        good_time = weights.sum()
        mean = (self.values[rows] * weights).sum() / good_time
        return float(mean), float(good_time / (span[1] - span[0]))


@dataclass(frozen=True)
class CheckedData:
    span: Span
    tags: dict[str, TagSeries]
    missing: dict[str, list[Span]]  # long stretches without a good reading, whatever the cause
    lab: pd.DataFrame
    issues: tuple[QualityIssue, ...]
    health: tuple[TagHealth, ...]


def check(data: AnalysisInput) -> CheckedData:
    times = data.readings.index.as_unit("ns").asi8
    interval = float(np.median(np.diff(times)))
    span = (int(times[0]), int(times[-1] + interval))
    shutdowns = [span_of(e) for e in data.events if e.type == "shutdown"]

    tags, missing, issues, health = {}, {}, [], []
    for meaning_id in data.readings.columns:
        checker = _TagChecker(MEANINGS[meaning_id], data.tags[meaning_id], data.rules, span)
        series = checker.run(times, data.readings[meaning_id].to_numpy(float), interval, shutdowns)
        tags[meaning_id] = series
        missing[meaning_id] = checker.missing_spans(series.times, series.interval)
        issues += checker.issues
        health.append(checker.health(series))

    lab, lab_issues = _check_lab(data)
    issues = sorted(issues + lab_issues, key=lambda issue: (issue.start, issue.kind, issue.meaning))
    return CheckedData(span, tags, missing, lab, tuple(issues), tuple(health))


class _TagChecker:
    def __init__(self, meaning: Meaning, tag: str, rules: RuleSet, span: Span):
        self.meaning, self.tag, self.rules, self.span = meaning, tag, rules, span
        self.issues: list[QualityIssue] = []

    def run(self, times: np.ndarray, values: np.ndarray, interval: float, shutdowns: list[Span]) -> TagSeries:
        present = ~np.isnan(values)
        times, values = times[present], values[present]
        if len(times) > 1:
            interval = float(np.median(np.diff(times)))  # a tag can be slower than the others

        outside = ~((values >= self.meaning.low) & (values <= self.meaning.high))
        spikes = _single_spikes(times, values, interval)
        stuck_runs = self._stuck_runs(times, values, interval, shutdowns)
        stuck = np.zeros(len(times), bool)
        for first, last in stuck_runs:
            stuck[first : last + 1] = True

        self._report_gaps(times, interval)
        limits = f"{self.meaning.low:g} to {self.meaning.high:g} {self.meaning.unit}"
        self._report_impossible(times[outside], interval, f"outside {limits}.")
        self._report_impossible(
            times[spikes & ~outside],
            interval,
            f"more than {SPIKE_RATIO} times the normal level and the readings next to it.",
        )
        self._report_stuck(times, values, interval, stuck_runs)

        good = ~(outside | spikes | stuck)
        return TagSeries(times[good], values[good], _weights(times[good], interval), interval)

    def missing_spans(self, times: np.ndarray, interval: float) -> list[Span]:
        """Stretches without a reading that last at least the gap limit."""
        limit = max(self.rules.gap_minutes * MINUTE, (LONGEST_STEP - 1) * interval)
        starts = np.concatenate([[self.span[0]], times + interval]).astype(np.int64)
        ends = np.concatenate([times, [self.span[1]]]).astype(np.int64)
        long = ends - starts >= limit
        return [(int(start), int(end)) for start, end in zip(starts[long], ends[long], strict=True)]

    def health(self, series: TagSeries) -> TagHealth:
        def total_hours(kind: IssueKind) -> float:
            return hours([span_of(i) for i in self.issues if i.kind == kind])

        return TagHealth(
            meaning=self.meaning.id,
            tag=self.tag,
            good_share=float(series.weights.sum() / (self.span[1] - self.span[0])),
            gap_hours=total_hours("gap"),
            stuck_hours=total_hours("stuck"),
            impossible_count=sum(i.count for i in self.issues if i.kind == "impossible"),
        )

    def _stuck_runs(
        self, times: np.ndarray, values: np.ndarray, interval: float, shutdowns: list[Span]
    ) -> list[tuple[int, int]]:
        """First and last position of each run of exactly equal values that lasts at least the limit."""
        if len(times) == 0:
            return []
        can_be_stuck = np.ones(len(times), bool)
        if self.meaning.units is MASS_FLOW:
            can_be_stuck &= values != 0
        for start, end in shutdowns:
            can_be_stuck &= (times < start) | (times >= end)

        breaks = (
            (values[1:] != values[:-1])
            | (np.diff(times) > LONGEST_STEP * interval)
            | (can_be_stuck[1:] != can_be_stuck[:-1])
        )
        first = np.concatenate([[0], np.flatnonzero(breaks) + 1])
        last = np.concatenate([first[1:] - 1, [len(times) - 1]])
        stuck = (
            can_be_stuck[first]
            & (times[last] - times[first] >= self.rules.stuck_minutes * MINUTE)
            & (last - first + 1 >= FEWEST_STUCK_READINGS)
        )
        return list(zip(first[stuck].tolist(), last[stuck].tolist(), strict=True))

    def _report_gaps(self, times: np.ndarray, interval: float) -> None:
        for start, end in self.missing_spans(times, interval):
            count = max(1, round((end - start) / interval))
            self._report("gap", start, end, count, f"No readings for {_duration(end - start)}.")

    def _report_stuck(
        self, times: np.ndarray, values: np.ndarray, interval: float, runs: list[tuple[int, int]]
    ) -> None:
        for first, last in runs:
            start, end = int(times[first]), int(times[last] + interval)
            message = (
                f"The value stays at {values[first]:.2f} {self.meaning.unit} for {_duration(end - start)}."
            )
            self._report("stuck", start, end, last - first + 1, message)

    def _report_impossible(self, times: np.ndarray, interval: float, problem: str) -> None:
        if len(times) == 0:
            return
        for fault in np.split(times, np.flatnonzero(np.diff(times) > SAME_FAULT) + 1):
            message = f"{_readings(len(fault))} {problem}"
            self._report("impossible", int(fault[0]), int(fault[-1] + interval), len(fault), message)

    def _report(self, kind: IssueKind, start: int, end: int, count: int, message: str) -> None:
        self.issues.append(
            QualityIssue(kind, self.meaning.id, self.tag, timestamp(start), timestamp(end), count, message)
        )


def _single_spikes(times: np.ndarray, values: np.ndarray, interval: float) -> np.ndarray:
    before, middle, after = values[:-2], values[1:-1], values[2:]
    neighbours_are_close = times[2:] - times[:-2] <= 2 * LONGEST_STEP * interval
    # A negative value is above any multiple of a negative neighbour, but it is no spike.
    jumps = neighbours_are_close & (middle > 0) & (middle > SPIKE_RATIO * np.maximum(before, after))

    # At almost no flow, noise alone is many times its neighbours. Compare with the level so far as well.
    positions = np.flatnonzero(jumps) + 1
    normal_level = _medians_so_far(values, positions)
    spikes = np.zeros(len(values), bool)
    spikes[positions] = (normal_level > 0) & (values[positions] > SPIKE_RATIO * normal_level)
    return spikes


def _medians_so_far(values: np.ndarray, positions: np.ndarray) -> np.ndarray:
    """For each position, the median of all values before it."""
    if len(positions) < MANY_MEDIANS:
        return np.array([np.median(values[:position]) for position in positions])
    finite = np.nan_to_num(values)  # pandas would leave infinite values out
    return pd.Series(finite).expanding().median().to_numpy()[positions - 1]


def _weights(times: np.ndarray, interval: float) -> np.ndarray:
    steps = np.append(np.diff(times), interval)[: len(times)]
    return np.where(steps <= LONGEST_STEP * interval, steps, interval)


def _check_lab(data: AnalysisInput) -> tuple[pd.DataFrame, list[QualityIssue]]:
    limits = data.lab.meaning.map(lambda m: (MEANINGS[m].low, MEANINGS[m].high))
    possible = np.array(
        [low <= v <= high for v, (low, high) in zip(data.lab.value, limits, strict=True)], bool
    )
    issues = [
        QualityIssue(
            "impossible",
            row.meaning,
            data.tags[row.meaning],
            row.sample_time,
            row.sample_time,
            1,
            f"The laboratory result {row.value:g} {MEANINGS[row.meaning].unit} is not possible.",
        )
        for row in data.lab[~possible].itertuples()
    ]
    return data.lab[possible], issues


def _readings(count: int) -> str:
    return "1 reading is" if count == 1 else f"{count} readings are"


def _duration(nanoseconds_: int) -> str:
    if nanoseconds_ < HOUR:
        return f"{nanoseconds_ / MINUTE:.0f} min"
    return f"{nanoseconds_ / HOUR:.1f} h"
