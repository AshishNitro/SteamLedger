import time

import numpy as np
import pandas as pd
import pytest

from app.engine.quality import MANY_MEDIANS, _medians_so_far, check


def issues(data, kind, meaning=None):
    return [i for i in check(data).issues if i.kind == kind and meaning in (None, i.meaning)]


def health(data, meaning):
    return next(h for h in check(data).health if h.meaning == meaning)


def test_clean_data_has_no_issues_and_full_health(make_plant):
    checked = check(make_plant(days=2).input())
    assert checked.issues == ()
    assert {h.good_share for h in checked.health} == {1.0}


def test_gap_shorter_than_the_limit_is_not_flagged(make_plant):
    plant = make_plant(days=2)
    plant.set("steam_flow", np.nan, plant.at(1), plant.at(1, 10 / 60))
    assert issues(plant.input(), "gap") == []


def test_gap_at_the_limit_is_flagged_with_its_exact_time(make_plant):
    plant = make_plant(days=2)
    plant.set("steam_flow", np.nan, plant.at(1), plant.at(1, 15 / 60))
    [gap] = issues(plant.input(), "gap")
    assert (gap.meaning, gap.tag, gap.count) == ("steam_flow", "TAG-steam_flow", 3)
    assert (gap.start, gap.end) == (plant.at(1), plant.at(1, 0.25))


def test_missing_rows_are_a_gap_in_every_tag(make_plant):
    plant = make_plant(days=2)
    keep = ~plant.rows(plant.at(1), plant.at(1, 2))
    plant.readings = plant.readings[keep]
    gaps = issues(plant.input(), "gap")
    assert {g.meaning for g in gaps} == set(plant.readings.columns)
    assert {(g.start, g.end) for g in gaps} == {(plant.at(1), plant.at(1, 2))}


def test_open_gaps_at_the_start_and_end_are_flagged(make_plant):
    plant = make_plant(days=2)
    plant.set("steam_flow", np.nan, plant.at(0), plant.at(0, 3))
    plant.set("steam_flow", np.nan, plant.at(1, 20), plant.at(2))
    assert [(g.start, g.end) for g in issues(plant.input(), "gap")] == [
        (plant.at(0), plant.at(0, 3)),
        (plant.at(1, 20), plant.at(2)),
    ]


def test_good_share_counts_the_missing_time(make_plant):
    plant = make_plant(days=2)
    plant.set("steam_flow", np.nan, plant.at(1), plant.at(1, 12))
    steam = health(plant.input(), "steam_flow")
    assert steam.good_share == pytest.approx(36 / 48)
    assert steam.gap_hours == 12


def test_a_tag_without_any_value_is_one_long_gap(make_plant):
    plant = make_plant(days=2)
    plant.readings["steam_flow"] = np.nan
    [gap] = issues(plant.input(), "gap")
    assert (gap.start, gap.end) == (plant.at(0), plant.at(2))
    assert health(plant.input(), "steam_flow").good_share == 0


def test_a_slower_tag_has_no_false_gaps(make_plant):
    plant = make_plant(days=2)
    every_third = np.arange(len(plant.index)) % 3 == 0
    plant.readings["condensate_temperature"] = plant.readings["condensate_temperature"].where(every_third)
    assert issues(plant.input(), "gap") == []
    assert health(plant.input(), "condensate_temperature").good_share == 1


def test_uneven_sampling_is_not_a_gap(make_plant):
    plant = make_plant(days=2)
    jitter = pd.to_timedelta(np.tile([0, 60, -60, 30], len(plant.index) // 4), unit="s")
    plant.readings.index = plant.index + jitter
    assert issues(plant.input(), "gap") == []


def test_repeated_value_shorter_than_the_limit_is_not_stuck(make_plant):
    plant = make_plant(days=2)
    plant.set("steam_flow", 4.4, plant.at(1), plant.at(1, 3))  # 36 readings span 175 min
    assert issues(plant.input(), "stuck") == []


def test_repeated_value_at_the_limit_is_stuck(make_plant):
    plant = make_plant(days=2)
    plant.set("steam_flow", 4.4, plant.at(1), plant.at(1, 3 + 5 / 60))  # 37 readings span 180 min
    [stuck] = issues(plant.input(), "stuck")
    assert (stuck.meaning, stuck.count) == ("steam_flow", 37)
    assert (stuck.start, stuck.end) == (plant.at(1), plant.at(1, 3 + 5 / 60))
    assert "4.40 t/h" in stuck.message


def test_stuck_readings_are_removed_from_good_data(make_plant):
    plant = make_plant(days=2)
    plant.set("steam_flow", 4.4, plant.at(1), plant.at(1, 12))
    steam = health(plant.input(), "steam_flow")
    assert steam.good_share == pytest.approx(36 / 48)
    assert steam.stuck_hours == 12


def test_a_flow_resting_at_zero_is_not_stuck(make_plant):
    plant = make_plant(days=2)
    plant.set("reflux_flow", 0.0, plant.at(1), plant.at(1, 12))
    assert issues(plant.input(), "stuck") == []


def test_a_pressure_resting_at_zero_is_stuck(make_plant):
    plant = make_plant(days=2)
    plant.set("column_dp", 0.0, plant.at(1), plant.at(1, 12))
    assert len(issues(plant.input(), "stuck", "column_dp")) == 1


def test_a_still_sensor_during_a_shutdown_is_not_stuck(make_plant):
    plant = make_plant(days=2)
    plant.set("top_temperature", 20.0, plant.at(1), plant.at(1, 12))
    assert len(issues(plant.input(), "stuck")) == 1
    plant.event("shutdown", plant.at(1), plant.at(1, 12))
    assert issues(plant.input(), "stuck") == []


def test_a_few_equal_readings_in_sparse_data_are_not_stuck(make_plant):
    plant = make_plant(days=30, minutes=1440)
    plant.set("steam_flow", 4.4, plant.at(3), plant.at(6))
    assert issues(plant.input(), "stuck") == []


def test_values_outside_the_physical_limits_are_flagged_and_removed(make_plant):
    plant = make_plant(days=2)
    plant.set("top_temperature", 9999.0, plant.at(1), plant.at(1, 2))
    [issue] = issues(plant.input(), "impossible")
    assert (issue.meaning, issue.count) == ("top_temperature", 24)
    assert (issue.start, issue.end) == (plant.at(1), plant.at(1, 2))
    assert issues(plant.input(), "gap") == []
    assert check(plant.input()).tags["top_temperature"].values.max() < 70


def test_infinite_values_are_impossible(make_plant):
    plant = make_plant(days=2)
    plant.set("steam_flow", np.inf, plant.at(1), plant.at(1, 1))
    assert issues(plant.input(), "impossible")[0].count == 12


def test_a_flickering_fault_is_one_issue(make_plant):
    plant = make_plant(days=2)
    for minutes in (0, 10, 25, 60):
        plant.set("feed_flow", -5.0, plant.at(1, minutes / 60), plant.at(1, (minutes + 5) / 60))
    [issue] = issues(plant.input(), "impossible")
    assert issue.count == 4


def test_one_huge_reading_inside_the_limits_is_flagged(make_plant):
    plant = make_plant(days=2)
    plant.set("steam_flow", 900.0, plant.at(1), plant.at(1, 5 / 60))
    [issue] = issues(plant.input(), "impossible")
    assert (issue.meaning, issue.count) == ("steam_flow", 1)
    assert check(plant.input()).tags["steam_flow"].values.max() < 5


def test_a_real_step_is_not_a_spike(make_plant):
    plant = make_plant(days=2)
    plant.scale("steam_flow", 5.0, plant.at(1), plant.at(2))
    assert issues(plant.input(), "impossible") == []


def test_temperatures_below_zero_are_no_spikes_and_are_checked_in_time(make_plant):
    plant = make_plant(days=60, minutes=1)
    plant.readings["top_temperature"] -= 90
    data = plant.input()
    started = time.perf_counter()
    assert issues(data, "impossible") == []
    assert time.perf_counter() - started < 5


def test_running_medians_are_the_same_for_few_and_for_many_positions():
    values = np.random.default_rng(1).normal(0, 1, 2 * MANY_MEDIANS)
    values[[50, 51, 300]] = np.inf, 9999.0, -np.inf
    positions = np.arange(1, len(values))
    expected = [np.median(values[:position]) for position in positions]
    np.testing.assert_array_equal(_medians_so_far(values, positions), expected)
    few = positions[-20:]
    np.testing.assert_array_equal(_medians_so_far(values, few), expected[-20:])


def test_impossible_laboratory_results_are_flagged_and_removed(make_plant):
    plant = make_plant(days=2)
    plant.set_lab("distillate_purity", 997.0, plant.at(1), plant.at(1, 2))
    checked = check(plant.input())
    [issue] = [i for i in checked.issues if i.kind == "impossible"]
    assert (issue.meaning, issue.count) == ("distillate_purity", 1)
    assert checked.lab.value.max() < 100
