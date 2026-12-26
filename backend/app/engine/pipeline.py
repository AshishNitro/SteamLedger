"""The complete analysis, from readings to deviations."""

from dataclasses import replace
from itertools import groupby

import numpy as np

from .baseline import ComparedPeriod, compare
from .deviations import group
from .meanings import MEANINGS, REQUIRED
from .periods import (
    EXCLUDING_CAUSES,
    Cause,
    MeasuredPeriod,
    PeriodMeter,
    can_judge_stability,
    cut,
    find_sections,
    without_flow,
)
from .quality import check
from .rules import RuleSet
from .summary import TIME_LABELS, quality_limits, steam_limits, summarize
from .timeline import Span, clip, merge, partition, span_of, timestamp
from .types import (
    EXCLUDING_EVENTS,
    AnalysisInput,
    AnalysisResult,
    BalancePoint,
    Exclusion,
    Period,
    QualityIssue,
)

# Change this when a change to the code can change a result.
ENGINE_VERSION = "2.0.1"


class NoReadings(ValueError):
    """There is not enough data to find the sampling interval."""


class MissingMeasurements(ValueError):
    def __init__(self, missing: list[str]):
        self.missing = missing
        super().__init__(
            f"Required measurements without data: {', '.join(MEANINGS[m].label for m in missing)}."
        )


def analyze(data: AnalysisInput) -> AnalysisResult:
    _refuse_unusable_input(data)
    checked = check(data)
    events = _event_spans(data)
    gaps = {m: spans for m, spans in checked.missing.items() if m in REQUIRED}
    all_gaps = [span for spans in gaps.values() for span in spans]
    no_feed = without_flow(checked.tags, "feed_flow", data.rules)
    breaks = merge([*(span for spans in events.values() for span in spans), *all_gaps, *no_feed])

    judged = can_judge_stability(checked.tags, data.rules)
    times = data.readings.index.as_unit("ns").asi8
    sections = find_sections(times, checked.tags, breaks, checked.span, data.rules) if judged else []
    spans, too_short = cut(sections, data.rules)
    meter = PeriodMeter(data, checked)
    measured = [meter.measure(span) for span in spans]

    shutdowns = clip(events.get("shutdown", []), checked.span)
    periods, deviations, steam_sentences = [], [], []
    if data.kind == "full":
        composition_is_measured = "feed_composition" in set(checked.lab.meaning)
        accepted = [span_of(interval) for interval in data.accepted]
        compared = compare(measured, data.rules, accepted, composition_is_measured)
        names = [_time_name(c) for c in compared]
        periods = [_to_period(number, c) for number, c in enumerate(compared)]
        deviations = group(periods, data.rules, meter.purity_limits, data.steam_cost_per_t)
        numbers = {p: d.index for d in deviations for p in d.periods}
        periods = [replace(p, deviation=numbers.get(p.index)) for p in periods]
        steam_sentences = steam_limits(data, periods, composition_is_measured)
    else:
        names = [m.cause if m.cause in EXCLUDING_CAUSES else "stable" for m in measured]

    named_periods = list(zip(spans, names, strict=True))
    rejected = merge([span for span, name in named_periods if name == Cause.BAD_DATA])
    no_steam = without_flow(checked.tags, "steam_flow", data.rules)
    dead_steam_meter = [part for span in rejected for part in clip(no_steam, span)]
    layers = [(name, [span]) for span, name in named_periods]
    layers += [(reason, events[reason]) for reason in TIME_LABELS if reason in events]
    layers += [("no_feed", no_feed), ("bad_data", all_gaps), ("too_short", too_short)]
    time_by_result = partition(checked.span, layers, rest="unstable" if judged else "not_checked")
    sentences = quality_limits(data, checked, time_by_result) + steam_sentences
    balance = _balance_points(measured, data.rules)

    return AnalysisResult(
        engine_version=ENGINE_VERSION,
        summary=summarize(data, checked.span, time_by_result, shutdowns, periods, deviations, sentences),
        tag_health=checked.health,
        issues=tuple(sorted([*checked.issues, *_balance_issues(balance)], key=lambda issue: issue.start)),
        balance=tuple(balance),
        exclusions=_exclusions(data, checked.span, gaps, dead_steam_meter, named_periods, time_by_result),
        periods=tuple(periods),
        deviations=tuple(deviations),
    )


def _refuse_unusable_input(data: AnalysisInput) -> None:
    if len(data.readings) < 2:
        raise NoReadings("At least two readings are needed.")
    if not (data.readings.index.is_monotonic_increasing and data.readings.index.is_unique):
        raise ValueError("Reading times must be sorted and unique.")
    if any(event.end < event.start for event in data.events):
        raise ValueError("An event ends before it starts.")
    if data.kind == "full":
        measured = {m for m in data.readings if data.readings[m].notna().any()} | set(data.lab.meaning)
        missing = [m for m in REQUIRED if m not in measured]
        if missing:
            raise MissingMeasurements(missing)


def _event_spans(data: AnalysisInput) -> dict[str, list[Span]]:
    spans: dict[str, list[Span]] = {}
    for event in data.events:
        if event.type in EXCLUDING_EVENTS:
            spans.setdefault(event.type, []).append(span_of(event))
    return spans


def _time_name(compared: ComparedPeriod) -> str:
    if compared.cause:
        return compared.cause
    return "off_spec" if compared.measured.basis == "feed" else compared.status


def _to_period(number: int, compared: ComparedPeriod) -> Period:
    measured, expected = compared.measured, compared.range
    return Period(
        index=number,
        start=timestamp(measured.span[0]),
        end=timestamp(measured.span[1]),
        status=compared.status,
        reason=compared.reason,
        grade=measured.grade,
        metrics=measured.metrics,
        basis=measured.basis,
        off_spec_share=measured.off_spec_share,
        purity_sampled_at=measured.purity_sampled_at and timestamp(measured.purity_sampled_at),
        expected=expected and expected.expected,
        expected_low=expected and expected.low,
        expected_high=expected and expected.high,
        comparables=compared.comparables,
    )


def _balance_points(measured: list[MeasuredPeriod], rules: RuleSet) -> list[BalancePoint]:
    return [
        BalancePoint(
            timestamp(period.span[0]),
            timestamp(period.span[1]),
            error,
            abs(error) <= rules.max_balance_error_pct,
        )
        for period in measured
        if (error := period.metrics["balance_error_pct"]) is not None
    ]


def _balance_issues(balance: list[BalancePoint]) -> list[QualityIssue]:
    """Periods in a row with the same kind of error are one issue."""
    runs = [(ok, list(run)) for (ok, _), run in groupby(balance, key=lambda p: (p.ok, p.error_pct > 0))]
    return [
        QualityIssue(
            "balance",
            None,
            None,
            points[0].start,
            points[-1].end,
            len(points),
            "Feed differs from distillate plus bottoms by "
            f"{np.mean([p.error_pct for p in points]):.1f} % on average.",
        )
        for ok, points in runs
        if not ok
    ]


def _exclusions(
    data: AnalysisInput,
    limits: Span,
    gaps: dict[str, list[Span]],
    dead_steam_meter: list[Span],
    named_periods: list[tuple[Span, str]],
    time_by_result: dict[str, list[Span]],
) -> tuple[Exclusion, ...]:
    found: list[tuple[Span, str, str]] = []
    for event in data.events:
        if event.type in EXCLUDING_EVENTS:
            label = TIME_LABELS[event.type]
            if event.type == "grade_change" and event.grade:
                label += f" to {event.grade}"
            found += [(part, event.type, label) for part in clip([span_of(event)], limits)]
    for meaning, spans in gaps.items():
        found += [(span, "bad_data", f"No good data: {MEANINGS[meaning].label}") for span in spans]
    found += [(span, "bad_data", "Reboiler steam flow is zero") for span in dead_steam_meter]
    found += [
        (span, str(name), TIME_LABELS[name]) for span, name in named_periods if name in EXCLUDING_CAUSES
    ]
    for reason in ("no_feed", "unstable", "too_short"):
        found += [(span, reason, TIME_LABELS[reason]) for span in time_by_result.get(reason, [])]
    return tuple(
        Exclusion(timestamp(start), timestamp(end), reason, label)
        for (start, end), reason, label in sorted(found)
    )
