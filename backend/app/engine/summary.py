"""Summarize a run, and say in plain sentences what limits the result."""

import math

import numpy as np

from .meanings import MEANINGS
from .periods import STABILITY_TAGS, can_judge_stability, slowest_stability_interval
from .quality import CheckedData
from .timeline import HOUR, Span, hours, merge, timestamp
from .types import AnalysisInput, Deviation, Period, Summary, TimeShare

# A sensor that repeats itself more than this is probably too coarse or fixed, and not only stuck once.
OFTEN_STUCK_SHARE = 0.2

STATUSES = ("normal", "high", "low", "insufficient", "excluded")
USABLE = {"normal", "high", "low", "off_spec", "stable"}
TIME_LABELS = {
    "normal": "Inside the expected range",
    "high": "Higher than the expected range",
    "low": "Lower than the expected range",
    "off_spec": "Off-spec product, compared per tonne of feed",
    "stable": "Stable with good data",
    "few_comparables": "Too few comparable periods",
    "no_purity": "No purity result",
    "no_composition": "No feed composition result",
    "little_product": "Too little product",
    "unknown_grade": "Grade without a purity limit",
    "balance": "Material balance error",
    "bad_data": "Missing or bad data",
    "shutdown": "Shutdown",
    "grade_change": "Grade change",
    "calibration": "Calibration",
    "quality_override": "Quality override",
    "no_feed": "No feed flow",
    "unstable": "Not stable or still settling",
    "too_short": "Stable time too short",
    "not_checked": "Stability not checked",
}


def summarize(
    data: AnalysisInput,
    limits: Span,
    time_by_result: dict[str, list[Span]],
    shutdowns: list[Span],
    periods: list[Period],
    deviations: list[Deviation],
    sentences: list[str],
) -> Summary:
    operating_hours = (limits[1] - limits[0]) / HOUR - hours(merge(shutdowns))
    usable_hours = sum(hours(spans) for name, spans in time_by_result.items() if name in USABLE)
    outside_deviations = [
        p for p in periods if p.expected is not None and p.deviation is None and p.basis == "product"
    ]
    errors = [abs(p.metrics["specific_steam"] / p.expected - 1) * 100 for p in outside_deviations]
    to_investigate = [d for d in deviations if d.level == "investigate"]
    excess = math.fsum(d.excess_steam_t for d in to_investigate)
    return Summary(
        data_start=timestamp(limits[0]),
        data_end=timestamp(limits[1]),
        operating_hours=operating_hours,
        usable_share=usable_hours / operating_hours if operating_hours else 0.0,
        time_shares=tuple(
            TimeShare(name, label, hours(time_by_result[name]), name in USABLE)
            for name, label in TIME_LABELS.items()
            if name in time_by_result
        ),
        period_counts={status: sum(p.status == status for p in periods) for status in STATUSES},
        deviations=len(to_investigate),
        watch_items=sum(d.level == "watch" for d in deviations),
        off_spec_warnings=sum(d.kind == "off_spec_steam" for d in deviations),
        excess_steam_t=excess,
        estimated_value=None if data.steam_cost_per_t is None else excess * data.steam_cost_per_t,
        range_coverage=float(np.mean([p.status == "normal" for p in outside_deviations])) if errors else None,
        baseline_error_pct=float(np.median(errors)) if errors else None,
        limits=tuple(sentences),
    )


def quality_limits(
    data: AnalysisInput, checked: CheckedData, time_by_result: dict[str, list[Span]]
) -> list[str]:
    sentences = []
    for health in checked.health:
        stuck_share = health.stuck_hours * HOUR / (checked.span[1] - checked.span[0])
        if stuck_share > OFTEN_STUCK_SHARE:
            sentences.append(
                f"{MEANINGS[health.meaning].label} repeats one value for {stuck_share * 100:.0f} % "
                "of the time. "
                "Check the sensor and its resolution, or raise the stuck sensor limit."
            )
    if "no_feed" in time_by_result:
        sentences.append(
            f"Feed flow is zero for {hours(time_by_result['no_feed']):.1f} h without a shutdown event. "
            "Add an event if the column was down."
        )
    unmeasured = [MEANINGS[m].label.lower() for m in STABILITY_TAGS if m not in checked.tags]
    if len(unmeasured) == len(STABILITY_TAGS):
        sentences.append(f"Stable periods cannot be found without {', '.join(unmeasured)}.")
    elif not can_judge_stability(checked.tags, data.rules):
        apart = slowest_stability_interval(checked.tags) / HOUR
        sentences.append(
            f"Readings are {apart:.1f} h apart. "
            f"Stable periods need a reading at least every {data.rules.window_minutes / 2:g} min."
        )
    elif unmeasured:
        sentences.append(f"Stability was checked without {', '.join(unmeasured)}.")
    return sentences


def steam_limits(data: AnalysisInput, periods: list[Period], composition_is_measured: bool) -> list[str]:
    sentences = [
        "Expected steam comes from past operation of this column. It is not the best possible steam use."
    ]
    if not composition_is_measured:
        sentences.append(
            "Feed composition is not measured, so the expected range is "
            f"{data.rules.missing_composition_factor:g} times wider."
        )
    if "reflux_flow" not in data.readings:
        sentences.append("Reflux flow is not measured, so excess reflux cannot be checked.")
    duties = [p.metrics["duty_gj_h"] for p in periods if p.metrics["steam_flow"] is not None]
    conditions = {"steam_pressure", "steam_temperature", "condensate_temperature"}
    if not conditions <= set(data.readings):
        sentences.append("Steam or condensate conditions are not measured, so there is no reboiler duty.")
    elif duties and all(duty is None for duty in duties):
        sentences.append("Steam pressure and temperature do not fit together, so there is no reboiler duty.")
    if data.steam_cost_per_t is None:
        sentences.append("No steam cost is set, so there is no estimated value.")
    return sentences
