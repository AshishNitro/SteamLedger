import time

import numpy as np
import pandas as pd
import pytest

from app.engine.pipeline import MissingMeasurements, NoReadings, analyze
from app.engine.units import to_canonical


@pytest.fixture
def messy_plant(make_plant):
    """Most things that go wrong in one data set."""
    plant = make_plant(days=40)
    plant.scale("steam_flow", 1.1, plant.at(30), plant.at(33))
    plant.event("shutdown", plant.at(6), plant.at(7))
    plant.event("calibration", plant.at(6, 20), plant.at(7, 5))
    plant.event("grade_change", plant.at(12), plant.at(12, 6), "B")
    plant.event("grade_change", plant.at(15), plant.at(15, 6), "A")
    plant.set("steam_flow", np.nan, plant.at(9), plant.at(9, 5))
    plant.set("column_pressure", 1.1, plant.at(10), plant.at(10, 9))
    plant.set("feed_flow", -99.0, plant.at(11), plant.at(11, 2))
    plant.scale("distillate_flow", 0.8, plant.at(20), plant.at(21))
    plant.set_lab("distillate_purity", 99.1, plant.at(22), plant.at(23))
    plant.drop_lab("distillate_purity", plant.at(24), plant.at(25, 12))
    for flow in ("feed_flow", "distillate_flow", "bottoms_flow", "steam_flow"):
        plant.scale(flow, 1.15, plant.at(35), plant.at(35, 4))
    return plant


def test_time_shares_count_every_hour_once(messy_plant):
    summary = analyze(messy_plant.input()).summary
    shares = {share.id: share.hours for share in summary.time_shares}
    assert sum(shares.values()) == pytest.approx(40 * 24, abs=1e-6)
    assert {"normal", "high", "off_spec", "no_purity", "few_comparables", "balance"} <= set(shares)
    assert (shares["shutdown"], shares["calibration"], shares["grade_change"]) == (24, 5, 12)
    assert shares["bad_data"] == pytest.approx(5 + 9 + 2)
    usable = sum(share.hours for share in summary.time_shares if share.usable)
    assert summary.usable_share == pytest.approx(usable / (40 * 24 - 24))


def test_excluded_time_never_overlaps_a_compared_period(messy_plant):
    result = analyze(messy_plant.input())
    compared = [p for p in result.periods if p.expected is not None]
    assert len(compared) > 50
    for period in compared:
        assert not [e for e in result.exclusions if e.start < period.end and e.end > period.start]


def test_the_expected_value_lies_inside_its_range(messy_plant):
    for period in analyze(messy_plant.input()).periods:
        if period.expected is not None:
            assert 0 < period.expected_low < period.expected < period.expected_high


def test_periods_are_in_time_order_and_do_not_overlap(messy_plant):
    periods = analyze(messy_plant.input()).periods
    assert [p.index for p in periods] == list(range(len(periods)))
    assert all(a.end <= b.start for a, b in zip(periods, periods[1:], strict=False))


def test_the_same_input_gives_the_same_result(messy_plant):
    assert analyze(messy_plant.input()) == analyze(messy_plant.input())


def test_the_unit_of_a_tag_does_not_change_the_result(messy_plant):
    original = analyze(messy_plant.input())
    in_pounds = messy_plant.readings["steam_flow"] * 2204.62262185
    messy_plant.readings["steam_flow"] = to_canonical(in_pounds.to_numpy(), "lb/h", "steam_flow")
    converted = analyze(messy_plant.input())
    assert [(p.status, p.comparables) for p in converted.periods] == [
        (p.status, p.comparables) for p in original.periods
    ]
    assert converted.summary.excess_steam_t == pytest.approx(original.summary.excess_steam_t, rel=1e-6)


def test_coverage_and_baseline_error_by_hand(quiet_plant):
    plant = quiet_plant()
    plant.set_specific_steam(1.1 * 1.02, 28)  # inside the range of 2.5 %
    plant.set_specific_steam(1.1 * 1.10, 30)  # one high period alone is not a deviation
    summary = analyze(plant.input()).summary
    # Periods 27 to 35 are compared. Eight of nine are inside. Two errors are 2 and 10 %, the others are 0.
    assert summary.period_counts == {"normal": 8, "high": 1, "low": 0, "insufficient": 27, "excluded": 0}
    assert summary.range_coverage == pytest.approx(8 / 9)
    assert summary.baseline_error_pct == pytest.approx(0, abs=0.01)


def test_deviations_do_not_lower_the_coverage(quiet_plant):
    plant = quiet_plant()
    plant.set_specific_steam(1.1 * 1.10, 28, 30)
    assert analyze(plant.input()).summary.range_coverage == 1


def test_missing_required_measurements_are_listed(make_plant):
    plant = make_plant(days=2)
    plant.readings = plant.readings.drop(columns="steam_flow")
    plant.readings["feed_flow"] = np.nan
    plant.drop_lab("distillate_purity", plant.at(0), plant.at(2))
    with pytest.raises(MissingMeasurements) as problem:
        analyze(plant.input())
    assert problem.value.missing == ["feed_flow", "steam_flow", "distillate_purity"]


def test_a_quality_check_works_with_any_single_tag(make_plant):
    for meaning in make_plant(days=2).readings:
        plant = make_plant(days=2)
        plant.readings = plant.readings[[meaning]]
        plant.lab = plant.lab.iloc[:0]
        plant.set(meaning, np.nan, plant.at(1), plant.at(1, 6))
        result = analyze(plant.input(kind="quality"))
        assert [(h.meaning, h.good_share, h.gap_hours) for h in result.tag_health] == [(meaning, 0.875, 6)]
        assert (result.periods, result.deviations, result.balance) == ((), (), ())


def test_a_quality_check_reports_the_balance_but_no_steam_result(make_plant):
    result = analyze(make_plant(days=2).input(kind="quality"))
    assert len(result.balance) == 6
    assert all(point.ok for point in result.balance)
    assert (result.periods, result.summary.excess_steam_t) == ((), 0)
    assert result.summary.usable_share == pytest.approx(47 / 48)


@pytest.mark.parametrize("rows", [0, 1])
def test_too_few_readings_are_refused(make_plant, rows):
    plant = make_plant(days=2)
    plant.readings = plant.readings.iloc[:rows]
    with pytest.raises(NoReadings):
        analyze(plant.input(kind="quality"))


@pytest.mark.parametrize("change", [lambda r: r.iloc[::-1], lambda r: pd.concat([r, r.tail(1)])])
def test_unsorted_or_repeated_times_are_refused(make_plant, change):
    plant = make_plant(days=2)
    plant.readings = change(plant.readings)
    with pytest.raises(ValueError, match="sorted and unique"):
        analyze(plant.input())


def test_a_column_that_was_down_all_the_time_has_no_result(make_plant):
    plant = make_plant(days=5)
    plant.event("shutdown", plant.at(-1), plant.at(6))
    result = analyze(plant.input())
    assert (result.periods, result.deviations) == ((), ())
    assert (result.summary.operating_hours, result.summary.usable_share) == (0, 0)
    assert (result.summary.range_coverage, result.summary.baseline_error_pct) == (None, None)


def test_one_huge_steam_reading_does_not_make_a_period_high(make_plant):
    plant = make_plant(days=12)
    time_of_spike = plant.period_start(28) + pd.Timedelta("2h")
    plant.readings.loc[time_of_spike, "steam_flow"] = 900.0
    assert analyze(plant.input()).periods[28].status == "normal"


def test_a_constant_signal_is_reported_as_a_limit(make_plant):
    plant = make_plant(days=5)
    plant.readings["column_pressure"] = 1.1
    result = analyze(plant.input())
    assert result.periods == ()
    assert (
        "Column pressure repeats one value for 100 % of the time. "
        "Check the sensor and its resolution, or raise the stuck sensor limit."
    ) in result.summary.limits


def test_readings_days_apart_cannot_show_stable_periods(make_plant):
    plant = make_plant(days=60, minutes=2 * 1440)
    result = analyze(plant.input(kind="quality"))
    assert result.balance == ()
    assert (
        "Readings are 48.0 h apart. Stable periods need a reading at least every 60 min."
        in result.summary.limits
    )


def test_a_result_without_a_steam_cost_says_why_there_is_no_value(make_plant):
    sentence = "No steam cost is set, so there is no estimated value."
    plant = make_plant(days=5)
    assert sentence in analyze(plant.input()).summary.limits
    assert sentence not in analyze(plant.input(steam_cost_per_t=30)).summary.limits


def test_six_months_run_in_time(make_plant):
    plant = make_plant(days=184)
    started = time.perf_counter()
    result = analyze(plant.input())
    assert time.perf_counter() - started < 20
    assert len(result.periods) == 552


def test_an_event_that_ends_before_it_starts_is_refused(make_plant):
    plant = make_plant(days=2)
    plant.event("shutdown", plant.at(1), plant.at(0))
    with pytest.raises(ValueError, match="ends before it starts"):
        analyze(plant.input())


def test_an_untyped_empty_lab_table_works(make_plant):
    empty = pd.DataFrame(columns=["meaning", "sample_time", "value"])
    assert len(analyze(make_plant(days=2).input(lab=empty, kind="quality")).balance) == 6
