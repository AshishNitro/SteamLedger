"""Every rule has a case just inside its limit and a case just outside, with a different result."""

import numpy as np
import pandas as pd
import pytest
from pydantic import ValidationError

from app.engine.pipeline import analyze
from app.engine.rules import RuleSet

FLOWS = ("feed_flow", "distillate_flow", "bottoms_flow", "steam_flow")


def covered(result, start, end):
    """True when one period spans the whole time."""
    return any(p.start <= start and p.end >= end for p in result.periods)


def first_after(result, time):
    return next(p for p in result.periods if p.start >= time)


@pytest.mark.parametrize(("limit", "flagged"), [(20, True), (21, False)])
def test_gap_minutes(quiet_plant, limit, flagged):
    plant = quiet_plant(days=2)
    plant.set("steam_flow", np.nan, plant.at(1), plant.at(1, 20 / 60))
    assert any(i.kind == "gap" for i in analyze(plant.input({"gap_minutes": limit})).issues) == flagged


@pytest.mark.parametrize(("limit", "flagged"), [(200, True), (210, False)])
def test_stuck_minutes(quiet_plant, limit, flagged):
    plant = quiet_plant(days=2)
    plant.set("steam_flow", 4.4, plant.at(1), plant.at(1, 205 / 60))  # 41 readings span 200 min
    assert any(i.kind == "stuck" for i in analyze(plant.input({"stuck_minutes": limit})).issues) == flagged


@pytest.mark.parametrize(("dropped", "status"), [(9, "insufficient"), (10, "excluded")])
def test_min_good_share(quiet_plant, dropped, status):
    plant = quiet_plant(days=2)
    single_readings = plant.period_start(1) + pd.to_timedelta(np.arange(dropped) * 10, unit="min")
    plant.readings.loc[single_readings, "steam_flow"] = np.nan
    period = analyze(plant.input()).periods[1]  # 87 of 96 readings is 90.6 %, 86 of 96 is 89.6 %
    assert period.status == status


def test_too_little_good_data_names_the_tag(quiet_plant):
    plant = quiet_plant(days=2)
    single_readings = plant.period_start(1) + pd.to_timedelta(np.arange(48) * 10, unit="min")
    plant.readings.loc[single_readings, "steam_flow"] = np.nan
    assert analyze(plant.input()).periods[1].reason == (
        "Reboiler steam flow has good data for 50 % of this period. The limit is 90 %."
    )


@pytest.mark.parametrize(
    ("error_pct", "status"), [(2.9, "normal"), (3.1, "excluded"), (-2.9, "normal"), (-3.1, "excluded")]
)
def test_max_balance_error_pct(quiet_plant, error_pct, status):
    plant = quiet_plant()
    bottoms_factor = 1 - error_pct / 100 * 10 / 6
    plant.scale("bottoms_flow", bottoms_factor, plant.period_start(28), plant.period_start(29))
    period = analyze(plant.input()).periods[28]
    assert period.status == status
    assert period.metrics["balance_error_pct"] == pytest.approx(error_pct, abs=0.01)


def ramped(plant, growth_per_hour):
    """All flows grow for one day. Over W hours the change is 2 x tanh(growth x W / 2) of the middle value."""
    hours = np.clip((plant.index - plant.at(1)) / pd.Timedelta("1h"), 0, 24)
    for flow in FLOWS:
        plant.readings[flow] *= np.exp(growth_per_hour * hours)
    return plant


@pytest.mark.parametrize(("growth", "stable"), [(0.0245, True), (0.0255, False)])
def test_max_feed_change_pct(quiet_plant, growth, stable):
    plant = ramped(quiet_plant(days=3), growth)  # 4.9 % and 5.1 % in 120 min
    assert covered(analyze(plant.input()), plant.at(1, 12), plant.at(1, 13)) == stable


@pytest.mark.parametrize(("window", "stable"), [(120, True), (125, False)])
def test_window_minutes(quiet_plant, window, stable):
    plant = ramped(quiet_plant(days=3), 0.0245)  # 4.9 % in 120 min, 5.1 % in 125 min
    assert (
        covered(analyze(plant.input({"window_minutes": window})), plant.at(1, 12), plant.at(1, 13)) == stable
    )


@pytest.mark.parametrize(("step", "stable"), [(0.050, True), (0.053, False)])
def test_max_pressure_change_pct(quiet_plant, step, stable):
    plant = quiet_plant(days=4)
    plant.scale(
        "column_pressure", 1 + step, plant.at(3), plant.at(4)
    )  # 0.050 / 1.025 = 4.9 %, 0.053 / 1.0265 = 5.2 %
    assert covered(analyze(plant.input()), plant.at(2, 23), plant.at(3, 0.9)) == stable


@pytest.mark.parametrize(("step", "stable"), [(1.4, True), (1.6, False)])
def test_max_top_temperature_change(quiet_plant, step, stable):
    plant = quiet_plant(days=4)
    plant.readings.loc[plant.rows(plant.at(3), plant.at(4)), "top_temperature"] += step
    assert covered(analyze(plant.input()), plant.at(2, 23), plant.at(3, 0.9)) == stable


@pytest.mark.parametrize("settle", [60, 90, 180])
def test_settle_minutes(quiet_plant, settle):
    plant = quiet_plant(days=6)
    plant.event("shutdown", plant.at(3), plant.at(4))
    period = first_after(analyze(plant.input({"settle_minutes": settle})), plant.at(3))
    assert period.start == plant.at(4, settle / 60)


@pytest.mark.parametrize(("open_hours", "count"), [(5, 1), (5 - 5 / 60, 0)])
def test_min_period_hours(quiet_plant, open_hours, count):
    plant = quiet_plant(days=6)
    plant.event("shutdown", plant.at(3), plant.at(4))
    plant.event("shutdown", plant.at(4, open_hours), plant.at(5))  # one hour of it is settling time
    result = analyze(plant.input())
    assert len([p for p in result.periods if plant.at(4) <= p.start < plant.at(5)]) == count
    assert any(e.reason == "too_short" for e in result.exclusions) == (count == 0)


@pytest.mark.parametrize(("limit", "lengths"), [(8, [8, 8]), (16, [16]), (15.5, [15.5])])
def test_max_period_hours(quiet_plant, limit, lengths):
    plant = quiet_plant(days=6)
    plant.event("shutdown", plant.at(3), plant.at(4))
    plant.event("shutdown", plant.at(4, 17), plant.at(5))
    periods = analyze(plant.input({"max_period_hours": limit})).periods
    inside = [p for p in periods if plant.at(4) <= p.start < plant.at(5)]
    assert [(p.end - p.start) / pd.Timedelta("1h") for p in inside] == lengths


@pytest.mark.parametrize(("limit", "status"), [(31.9, "normal"), (32.1, "insufficient")])
def test_min_product_t(quiet_plant, limit, status):
    assert (
        analyze(quiet_plant().input({"min_product_t": limit})).periods[28].status == status
    )  # 8 h x 4 t/h = 32 t


@pytest.mark.parametrize(("feed", "status"), [(11.0, "normal"), (11.2, "insufficient")])
def test_feed_tolerance_pct(quiet_plant, feed, status):
    plant = quiet_plant()
    for flow in FLOWS:
        plant.scale(flow, feed / 10, plant.at(10), plant.at(12))
    period = first_after(analyze(plant.input()), plant.at(10))  # 1 / 11 = 9.1 %, 1.2 / 11.2 = 10.7 %
    assert period.status == status


@pytest.mark.parametrize(("factor", "status"), [(1.050, "normal"), (1.055, "insufficient")])
def test_pressure_tolerance_pct(quiet_plant, factor, status):
    plant = quiet_plant()
    plant.scale("column_pressure", factor, plant.at(10), plant.at(12))
    period = first_after(
        analyze(plant.input()), plant.at(10, 1)
    )  # 0.050 / 1.050 = 4.8 %, 0.055 / 1.055 = 5.2 %
    assert period.status == status


@pytest.mark.parametrize(("composition", "status"), [(43.9, "normal"), (44.1, "insufficient")])
def test_composition_tolerance(quiet_plant, composition, status):
    plant = quiet_plant()
    plant.set_lab("feed_composition", 40.0, plant.at(0), plant.period_start(28))
    plant.set_lab("feed_composition", composition, plant.period_start(28), plant.at(12))
    assert analyze(plant.input()).periods[28].status == status


def test_min_comparables(quiet_plant):
    plant = quiet_plant()
    plant.event("grade_change", plant.at(10), plant.at(10), "B")
    # The history of grade A shows the normal spread, so only the number of comparables decides in grade B.
    in_grade_b = [p for p in analyze(plant.input({"min_comparables": 3})).periods if p.grade == "B"]
    assert (in_grade_b[2].status, in_grade_b[2].reason) == (
        "insufficient",
        "Only 2 comparable periods. The limit is 3.",
    )
    assert (in_grade_b[3].status, len(in_grade_b[3].comparables)) == ("normal", 3)


@pytest.mark.parametrize(("limit", "used"), [(29, 29), (30, 30), (31, 30)])
def test_max_comparables(quiet_plant, limit, used):
    assert len(analyze(quiet_plant().input({"max_comparables": limit})).periods[30].comparables) == used


@pytest.mark.parametrize(("multiplier", "status"), [(2.5, "normal"), (2.4, "high")])
def test_spread_multiplier(quiet_plant, multiplier, status):
    plant = quiet_plant()
    for number in range(8, 28):
        plant.set_specific_steam(1.1 * (1.02 if number % 2 else 0.98), number)
    plant.set_specific_steam(1.1 * 1.24, 28)
    # Every error is 2 %, in 3 spells. The t value is 8.889 for 2.5 and 7.713 for 2.4,
    # so the half width 1.4826 x 2 % x t is 26.4 % and 22.9 %.
    assert analyze(plant.input({"spread_multiplier": multiplier})).periods[28].status == status


@pytest.mark.parametrize(("excess_pct", "status"), [(2.4, "normal"), (2.6, "high")])
def test_min_range_pct(quiet_plant, excess_pct, status):
    plant = quiet_plant()
    plant.set_specific_steam(1.1 * (1 + excess_pct / 100), 28)
    assert analyze(plant.input()).periods[28].status == status


@pytest.mark.parametrize(("excess_pct", "status"), [(3.2, "normal"), (3.3, "high")])
def test_missing_composition_factor(quiet_plant, excess_pct, status):
    plant = quiet_plant()
    plant.drop_lab("feed_composition", plant.at(0), plant.at(12))
    plant.set_specific_steam(1.1 * (1 + excess_pct / 100), 28)  # 1.3 x 2.5 % = 3.25 %
    assert analyze(plant.input()).periods[28].status == status


@pytest.mark.parametrize(("last_high", "deviations"), [(28, 0), (29, 1)])
def test_min_high_periods(quiet_plant, last_high, deviations):
    plant = quiet_plant()
    plant.set_specific_steam(1.21, 28, last_high)
    result = analyze(plant.input())
    assert result.periods[28].status == "high"
    assert len(result.deviations) == deviations


@pytest.mark.parametrize(("extra_minutes", "deviations"), [(0, 1), (5, 2)])
def test_merge_gap_hours(quiet_plant, extra_minutes, deviations):
    plant = quiet_plant()
    plant.set_specific_steam(1.21, 28, 35)
    stop = plant.period_start(29)
    # 23 h shutdown and 1 h settling put exactly 24 h between the high periods.
    plant.event("shutdown", stop, stop + pd.Timedelta(hours=23, minutes=extra_minutes))
    assert len(analyze(plant.input({"min_high_periods": 1})).deviations) == deviations


@pytest.mark.parametrize(("limit", "found"), [(3.9, 1), (4.1, 0)])
def test_watch_increase_pct(quiet_plant, limit, found):
    plant = quiet_plant()
    plant.set_specific_steam(1.1 * 1.04, 28, 29)
    assert len(analyze(plant.input({"watch_increase_pct": limit})).deviations) == found


@pytest.mark.parametrize(("limit", "level"), [(3.9, "investigate"), (4.1, "watch")])
def test_investigate_increase_pct(quiet_plant, limit, level):
    plant = quiet_plant()
    plant.set_specific_steam(1.1 * 1.04, 28, 29)
    [deviation] = analyze(plant.input({"investigate_increase_pct": limit})).deviations
    assert deviation.level == level


@pytest.mark.parametrize(("limit", "status"), [(9.9, "insufficient"), (10.1, "normal")])
def test_lab_validity_hours(quiet_plant, limit, status):
    plant = quiet_plant()
    plant.drop_lab("distillate_purity", plant.period_start(27), plant.period_start(29))
    plant.add_lab("distillate_purity", plant.period_start(27) + pd.Timedelta("2h"), 99.7)
    # The sample is 6 h older than period 28, and the middle of period 28 is 4 h later.
    assert analyze(plant.input({"lab_validity_hours": limit})).periods[28].status == status


@pytest.mark.parametrize(
    "values",
    [
        {"min_period_hours": 8, "max_period_hours": 7.5},
        {"min_comparables": 20, "max_comparables": 19},
        {"watch_increase_pct": 5.1},
        {"investigate_increase_pct": 2.9},
    ],
)
def test_rules_that_can_never_give_a_result_are_refused(values):
    with pytest.raises(ValidationError, match="must not be larger"):
        RuleSet(**values)


def test_every_rule_has_a_test():
    tested = {name.removeprefix("test_") for name in globals() if name.startswith("test_")}
    assert set(RuleSet.model_fields) <= tested
