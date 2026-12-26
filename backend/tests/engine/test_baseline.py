from dataclasses import replace

import numpy as np
import pandas as pd
import pytest

from app.engine.pipeline import analyze
from app.engine.types import Interval


def two_levels(quiet_plant):
    """1.08 for 14 periods, then 1.12 for 14 periods, so the errors of periods 8 to 27 are known by hand."""
    plant = quiet_plant(days=13)
    plant.set_lab("feed_composition", 40.0, plant.at(0), plant.at(13))
    plant.set_specific_steam(1.08, 0, 13)
    plant.set_specific_steam(1.12, 14, 27)
    return plant


def test_median_and_range_by_hand(quiet_plant):
    period = analyze(two_levels(quiet_plant).input()).periods[28]
    # The two middle values are 1.08 and 1.12. Six errors are 0 and fourteen are 0.04 / 1.08, so the median
    # error is 0.04 / 1.08. They started in 3 separate spells of 3 days, which leaves 2 degrees of freedom.
    # P(z < 2.5) = 0.99379, and the t value there is (2p - 1) x sqrt(2 / (4p(1 - p))) = 8.889.
    half_width = 1.10 * 8.889 * 1.4826 * 0.04 / 1.08
    assert period.comparables == tuple(range(28))
    assert period.expected == pytest.approx(1.10, rel=1e-4)
    assert period.expected_low == pytest.approx(1.10 - half_width, rel=1e-3)
    assert period.expected_high == pytest.approx(1.10 + half_width, rel=1e-3)


def test_the_range_gets_narrower_when_errors_cover_more_days(quiet_plant):
    plant = quiet_plant(days=13)
    for number in range(8, 36):
        plant.set_specific_steam(1.1 * (1.02 if number % 2 else 0.98), number)
    periods = analyze(plant.input()).periods
    widths = [periods[n].expected_high / periods[n].expected - 1 for n in (34, 35, 36)]
    # Period 35 starts the fourth spell of 3 days. t is 8.889 with 2 degrees of freedom and 5.405 with 3.
    assert widths == pytest.approx([8.889 * 1.4826 * 0.02] * 2 + [5.405 * 1.4826 * 0.02], rel=2e-3)


def test_there_is_no_result_until_errors_cover_three_spells_of_days(quiet_plant):
    periods = analyze(quiet_plant().input()).periods
    assert {p.reason for p in periods[8:27]} == {
        "The history is too short to know the normal spread of specific steam."
    }
    assert {(p.status, p.expected) for p in periods[8:27]} == {("insufficient", None)}
    assert {p.status for p in periods[27:]} == {"normal"}


def test_identical_history_still_has_the_smallest_width(quiet_plant):
    period = analyze(quiet_plant().input()).periods[28]
    assert period.expected_low == pytest.approx(1.1 * (1 - 0.025), rel=1e-4)
    assert period.expected_high == pytest.approx(1.1 * (1 + 0.025), rel=1e-4)


def test_steam_below_the_range_is_low(quiet_plant):
    plant = quiet_plant()
    plant.set_specific_steam(1.1 * 0.97, 28)
    assert analyze(plant.input()).periods[28].status == "low"


@pytest.mark.parametrize(
    ("exponent", "corrected_exponent"),
    [(-0.5, -0.5), (0, 0), (1, 0), (-2, -1)],
    ids=[
        "follows the history",
        "no effect",
        "richer feed cannot need more steam",
        "at most steam per t feed",
    ],
)
def test_expected_steam_follows_feed_composition(quiet_plant, exponent, corrected_exponent):
    plant = quiet_plant()
    for number in range(35):
        composition = 42.0 if number == 30 else 41.0 if number % 2 else 39.0
        span = plant.period_start(number), plant.period_start(number + 1)
        plant.set_lab("feed_composition", composition, *span)
        plant.set_specific_steam(1.1 * (composition / 40) ** exponent, number)
    period = analyze(plant.input()).periods[30]
    assert period.comparables == tuple(range(30))
    corrected = [1.1 * (z / 40) ** exponent * (42 / z) ** corrected_exponent for z in (39, 41)]
    assert period.expected == pytest.approx(sum(corrected) / 2, rel=1e-3)


@pytest.mark.parametrize(
    ("steam_factor", "distillate_factor", "status"),
    [
        (1.0, 0.95, "excluded"),  # 5.3 % high, and the 2 % of feed that is missing explains all of it
        (1.02, 0.95, "excluded"),  # 2.0 % is left, inside the 2.5 % range
        (1.03, 0.95, "high"),  # 3.0 % is left
        (1.06, 1.05, "normal"),  # a meter that reads high hides steam: 1.06 / 1.05 = +1.0 %
        (1.09, 1.05, "high"),  # +3.8 % high although the balance error has the other sign
    ],
)
def test_a_balance_error_that_explains_high_steam_is_not_called_high(
    quiet_plant, steam_factor, distillate_factor, status
):
    plant = quiet_plant()
    span = plant.period_start(28), plant.period_start(29)
    plant.scale("steam_flow", steam_factor, *span)
    plant.scale("distillate_flow", distillate_factor, *span)
    result = analyze(plant.input())
    assert result.periods[28].status == status
    assert (28 in result.periods[29].comparables) == (status == "normal")
    excluded = [(e.start, e.end) for e in result.exclusions if e.reason == "balance"]
    assert excluded == ([span] if status == "excluded" else [])


def test_the_reason_names_the_balance_error(quiet_plant):
    plant = quiet_plant()
    plant.scale("distillate_flow", 0.95, plant.period_start(28), plant.period_start(29))
    assert analyze(plant.input()).periods[28].reason == (
        "Specific steam looks 5.3 % high, but the material balance error of 2.0 % can explain it."
    )


@pytest.mark.parametrize("seed", [1, 2, 3, 4])
def test_slow_natural_drift_is_not_a_deviation(make_plant, seed):
    plant = make_plant(days=180, minutes=15, seed=seed, shift_noise=0)
    # Weather, feed, and habits change over days: 1.5 % spread, and half of a drift is left after 2 days.
    steps = np.random.default_rng(seed).normal(0, 1, len(plant.index))
    keep = 0.5 ** (1 / (2 * 96))
    drift = pd.Series(steps).ewm(alpha=1 - keep, adjust=False).mean().to_numpy()
    plant.readings["steam_flow"] *= 1 + 0.015 * drift / drift.std()
    assert len(analyze(plant.input()).deviations) <= 1


def test_no_baseline_uses_a_later_period(make_plant):
    periods = analyze(make_plant(days=30).input()).periods
    for period in periods:
        assert all(periods[c].end <= period.start for c in period.comparables)
    assert periods[-1].comparables[-1] > 60


def test_later_data_does_not_change_earlier_results(make_plant):
    plant, changed = make_plant(days=20), make_plant(days=20)
    for flow in ("feed_flow", "distillate_flow", "bottoms_flow"):
        changed.scale(flow, 1.3, changed.at(12), changed.at(20))
    changed.scale("steam_flow", 2, changed.at(12), changed.at(20))
    changed.set_lab("distillate_purity", 99.0, changed.at(12), changed.at(20))

    original = [p for p in analyze(plant.input()).periods if p.end <= plant.at(12)]
    assert len(original) == 35
    # The change also ends the period that was still open, so compare only the finished ones.
    assert [replace(p, deviation=None) for p in analyze(changed.input()).periods[:35]] == original


def test_grades_are_never_compared_with_each_other(make_plant):
    plant = make_plant(days=20)
    plant.event("grade_change", plant.at(8), plant.at(8, 2), "B")
    periods = analyze(plant.input()).periods
    assert next(p for p in periods if p.grade == "B").reason == "Only 0 comparable periods. The limit is 8."
    assert periods[-1].status == "normal"
    assert {periods[c].grade for c in periods[-1].comparables} == {"B"}


def test_the_nearest_matches_are_used_first(quiet_plant):
    plant = quiet_plant()
    for number in range(35):
        composition = 40.0 if number in (1, 3, 5, 7, 9, 30) else 43.0
        plant.set_lab(
            "feed_composition", composition, plant.period_start(number), plant.period_start(number + 1)
        )
    period = analyze(plant.input({"min_comparables": 5, "max_comparables": 5})).periods[30]
    assert period.comparables == (1, 3, 5, 7, 9)


def test_an_ongoing_problem_does_not_become_the_new_normal(make_plant):
    plant = make_plant(days=30)
    plant.scale("steam_flow", 1.08, plant.period_start(30), plant.at(30))
    periods = analyze(plant.input()).periods
    assert {p.status for p in periods[30:]} == {"high"}
    assert periods[-1].expected == pytest.approx(1.1, rel=0.01)


def test_time_that_an_engineer_accepts_joins_later_baselines(make_plant):
    plant = make_plant(days=30)
    plant.scale("steam_flow", 1.08, plant.period_start(30), plant.at(30))
    accepted = (Interval(plant.period_start(30), plant.period_start(60)),)
    assert set(range(30, 60)).isdisjoint(analyze(plant.input()).periods[-1].comparables)
    last = analyze(plant.input(accepted=accepted)).periods[-1]
    assert set(range(30, 60)) & set(last.comparables)
    assert last.status == "normal"


def test_evidence_is_not_used_for_matching(make_plant):
    plant, changed = make_plant(days=18), make_plant(days=18)
    for meaning in ("reflux_flow", "feed_temperature", "condensate_temperature", "column_dp"):
        changed.scale(meaning, 1.2, changed.at(10), changed.at(18))

    def results(data):
        return [
            (p.status, p.expected, p.expected_low, p.expected_high, p.comparables)
            for p in analyze(data).periods
        ]

    assert results(plant.input()) == results(changed.input())


def test_a_period_without_a_feed_sample_is_not_compared(make_plant):
    plant = make_plant(days=12)
    last_sample = plant.period_start(27) + pd.Timedelta("4h")
    plant.drop_lab("feed_composition", last_sample, plant.period_start(29))
    periods = analyze(plant.input()).periods
    assert periods[28].reason == "No valid laboratory result for feed composition in this period."
    assert periods[28].status == "insufficient"
    assert 28 not in periods[29].comparables


def test_unmeasured_feed_composition_widens_the_range_and_says_so(quiet_plant):
    plant = quiet_plant()
    plant.drop_lab("feed_composition", plant.at(0), plant.at(12))
    result = analyze(plant.input())
    assert result.periods[28].expected_high == pytest.approx(1.1 * (1 + 0.025 * 1.3), rel=1e-4)
    assert (
        "Feed composition is not measured, so the expected range is 1.3 times wider." in result.summary.limits
    )


@pytest.mark.parametrize("seed", [1, 2, 3])
def test_normal_variation_rarely_looks_high(make_plant, seed):
    periods = analyze(make_plant(days=100, seed=seed, shift_noise=0.015).input()).periods
    compared = [p for p in periods if p.expected is not None]
    assert len(compared) > 260
    assert np.mean([p.status == "high" for p in compared]) < 0.03


@pytest.mark.parametrize(("accepted_hours", "used"), [(3.9, False), (4.1, True)])
def test_an_accepted_time_applies_to_periods_that_it_covers_by_half(quiet_plant, accepted_hours, used):
    plant = quiet_plant()
    plant.set_specific_steam(1.21, 28)
    start = plant.period_start(28)
    accepted = (Interval(start, start + pd.Timedelta(hours=accepted_hours)),)
    assert (28 in analyze(plant.input(accepted=accepted)).periods[29].comparables) == used
