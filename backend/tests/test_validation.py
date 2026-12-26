"""The validation must count correctly, or its numbers prove nothing."""

from types import SimpleNamespace

import numpy as np
import pandas as pd
import pytest

from app import validation
from app.simulator.types import PlantedProblem

START = pd.Timestamp("2026-05-01", tz="UTC")


def day(number):
    return START + pd.Timedelta(days=number)


def planted(first, last, increase_pct, kind="trap_leak"):
    return PlantedProblem(kind, day(first), day(last), increase_pct, increase_pct < 3, kind == "weak_feed")


def found(first, last, level="investigate", excess_t=10.0, kind="high_steam"):
    return SimpleNamespace(start=day(first), end=day(last), level=level, excess_steam_t=excess_t, kind=kind)


def period(number, feed=10.0, steam=1.2, **changes):
    values = {
        "index": number,
        "start": START + pd.Timedelta(hours=8 * number),
        "end": START + pd.Timedelta(hours=8 * number + 8),
        "status": "normal",
        "grade": "A",
        "basis": "product",
        "off_spec_share": 0.0,
        "expected": 1.2,
        "deviation": None,
        "metrics": {
            "feed_flow": feed,
            "column_pressure": 1.1,
            "feed_composition": 40.0 + number % 3,
            "specific_steam": steam,
        },
    }
    return SimpleNamespace(**values | changes)


@pytest.fixture
def readings():
    index = pd.date_range(START, day(40), freq="1h", inclusive="left")
    return pd.DataFrame({"steam_flow": 5.0, "feed_temperature": 60.0}, index=index)


@pytest.mark.parametrize(
    ("increase_pct", "band"),
    [(6.0, "6 % or more"), (5.9, "3 to 6 %"), (3.0, "3 to 6 %"), (2.9, "hard, below 3 %")],
)
def test_the_band_follows_the_true_increase(readings, increase_pct, band):
    assert validation.judge(planted(10, 15, increase_pct), [], readings).band == band


def test_a_case_takes_the_highest_level_and_the_outer_limits(readings):
    deviations = [
        found(9, 11, "watch", 7),
        found(12, 14, "investigate", 20),
        found(20, 22, "investigate", 99),
    ]
    case = validation.judge(planted(10, 15, 5.0), deviations, readings)
    assert case.level == "investigate"
    assert (case.start_error_h, case.end_error_h) == (-24, -24)
    assert case.found_excess_t == 27
    # 5 days x 24 h x 5 t/h = 600 t of steam, of which 5 / 105 is extra.
    assert case.true_excess_t == pytest.approx(600 * 5 / 105)


def test_a_problem_without_a_deviation_is_missed(readings):
    case = validation.judge(planted(10, 15, 5.0), [found(15.1, 16)], readings)
    assert (case.level, case.start_error_h, case.end_error_h, case.found_excess_t) == (None, None, None, 0)


def test_fouling_starts_when_the_lost_feed_temperature_explains_three_percent(readings):
    # The feed loses 1, 2, ... 10 degC on ten days, 5.5 on average. With a mean increase of 5.5 % each
    # degree stands for 1 %, so the third day passes 3 %.
    for number in range(10):
        rows = (readings.index >= day(10 + number)) & (readings.index < day(11 + number))
        readings.loc[rows, "feed_temperature"] -= number + 1
    problem = planted(10, 20, 5.5, "preheater_fouling")
    case = validation.judge(problem, [found(14, 20)], readings)
    assert case.start_error_h == 48


def test_false_alarms_are_counted_by_level_and_a_weak_feed_is_no_steam_problem():
    problems = [planted(10, 15, 6.0), planted(20, 21, -16.0, "weak_feed")]
    deviations = [
        found(14, 17),
        found(20, 21, kind="off_spec_steam"),
        found(25, 26),
        found(30, 31, "watch"),
        found(12, 13, "watch"),
    ]
    assert validation.count_false(deviations, problems, "investigate") == 2
    assert validation.count_false(deviations, problems, "watch") == 1


def test_false_hours_are_a_share_of_the_compared_normal_time():
    periods = [period(n, deviation=0 if n in (2, 3) else 1 if n == 5 else None) for n in range(9)]
    periods[7] = period(7, expected=None)
    levels = {0: "investigate", 1: "watch"}
    # Period 3 to 5 is inside the problem. Of the other 5 compared periods, one is in "investigate".
    problem = PlantedProblem("trap_leak", periods[3].start, periods[5].end, 6.0, False, False)
    assert validation.hours_in_normal_time(periods, levels, [problem]) == (5 * 8, 8)


def test_a_model_only_learns_from_earlier_periods():
    rng = np.random.default_rng(1)
    feeds = rng.uniform(8, 12, 90)
    periods = [period(n, feed, 1.2 + 0.05 * (feed - 10)) for n, feed in enumerate(feeds)]
    later_steam_is_wild = [p if p.index < 60 else period(p.index, feeds[p.index], 9.0) for p in periods]
    evaluated = set(range(30, 60))
    for model in validation.MODELS.values():
        original = validation.errors_on_later_data(model(), periods, evaluated)
        assert len(original) == 30
        np.testing.assert_array_equal(
            original, validation.errors_on_later_data(model(), later_steam_is_wild, evaluated)
        )
    ridge = validation.errors_on_later_data(validation.MODELS["ridge regression"](), periods, evaluated)
    assert np.median(ridge) < 0.5  # steam follows feed flow in a line, so a line must predict it


def test_a_model_does_not_learn_from_flagged_or_off_spec_periods():
    steady = [period(n) for n in range(40)]
    disturbed = [
        period(5, steam=9.0, status="high"),
        period(6, steam=9.0, status="excluded"),
        period(7, steam=9.0, basis="feed", off_spec_share=1.0),
        period(8, steam=9.0, off_spec_share=0.5),
    ]
    periods = [next((d for d in disturbed if d.index == p.index), p) for p in steady]
    for model in validation.MODELS.values():
        errors = validation.errors_on_later_data(model(), periods, set(range(30, 40)))
        assert errors == pytest.approx([0] * 10, abs=1e-6)


def test_the_models_never_see_what_repeats_the_steam_flow():
    forbidden = {"steam_flow", "steam_t", "specific_steam", "duty_gj_h", "reflux_flow", "reflux_ratio"}
    assert forbidden.isdisjoint(validation.NUMBER_INPUTS)


@pytest.mark.parametrize(("text", "seeds"), [("4", [4]), ("1-3", [1, 2, 3]), ("1-2,5", [1, 2, 5])])
def test_seeds_are_read_as_numbers_and_ranges(text, seeds):
    assert validation.read_seeds(text) == seeds


def test_one_simulated_plant_from_start_to_end():
    result = validation.validate_seed(1)
    assert [c.kind for c in result.cases] == [
        "trap_leak",
        "trap_leak",
        "preheater_fouling",
        "flooding",
        "trap_leak",
        "excess_reflux",
    ]
    assert {c.level for c in result.cases if c.band == "6 % or more"} == {"investigate"}
    assert result.months == pytest.approx(184 / 30.4, rel=0.01)
    lengths = {len(errors) for errors in result.model_errors.values()}
    assert len(lengths) == 1  # every model is judged on the same periods
    assert lengths.pop() > 150
    report = validation.describe([result])
    assert "This is simulated data. It does not prove accuracy on a real column." in report
