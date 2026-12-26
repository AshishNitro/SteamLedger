import numpy as np
import pandas as pd
import pytest

from app.engine.pipeline import analyze


def hours(period):
    return (period.end - period.start) / pd.Timedelta("1h")


def period_at(result, time):
    return next(p for p in result.periods if p.start <= time < p.end)


def overlapping(result, start, end):
    return [p for p in result.periods if p.start < end and p.end > start]


def test_steady_operation_is_cut_into_periods(make_plant):
    plant = make_plant(days=2)
    periods = analyze(plant.input()).periods
    assert periods[0].start == plant.at(0, 1)
    assert [hours(p) for p in periods] == [8, 8, 8, 8, 8, 7]


def test_a_feed_step_ends_the_period_and_waits_for_settling(make_plant):
    plant = make_plant(days=3)
    for flow in ("feed_flow", "distillate_flow", "bottoms_flow", "steam_flow"):
        plant.scale(flow, 1.2, plant.at(1), plant.at(3))
    periods = analyze(plant.input()).periods
    before = [p for p in periods if p.start < plant.at(1)][-1]
    after = next(p for p in periods if p.start >= plant.at(1))
    assert before.end <= plant.at(1, 0.5)
    assert plant.at(1, 1) <= after.start <= plant.at(1, 1.5)
    assert after.metrics["feed_flow"] == pytest.approx(12, rel=0.01)


def test_a_steam_step_does_not_hide_itself_as_unstable(make_plant):
    clean, high = make_plant(days=6), make_plant(days=6)
    high.scale("steam_flow", 1.3, high.at(3), high.at(6))
    spans = [[(p.start, p.end) for p in analyze(plant.input()).periods] for plant in (clean, high)]
    assert spans[0] == spans[1]


def test_grade_follows_the_end_of_each_change_and_the_transition_is_excluded(make_plant):
    plant = make_plant(days=8)
    plant.event("grade_change", plant.at(3), plant.at(3, 6), "B")
    plant.event("grade_change", plant.at(6), plant.at(6, 6), "A")
    result = analyze(plant.input())
    assert overlapping(result, plant.at(3), plant.at(3, 6)) == []
    assert [period_at(result, plant.at(day)).grade for day in (2, 5, 7)] == ["A", "B", "A"]


def test_an_instant_grade_change_still_separates_the_grades(make_plant):
    plant = make_plant(days=4)
    plant.event("grade_change", plant.at(2), plant.at(2), "B")
    result = analyze(plant.input())
    assert [p.grade for p in result.periods if p.end <= plant.at(2)] == ["A"] * 6
    assert {p.grade for p in result.periods if p.start >= plant.at(2)} == {"B"}
    assert not any(p.start < plant.at(2) < p.end for p in result.periods)


def test_a_grade_without_a_purity_limit_gives_no_result(make_plant):
    plant = make_plant(days=4)
    plant.event("grade_change", plant.at(2), plant.at(2, 1), "X")
    period = period_at(analyze(plant.input()), plant.at(3))
    assert (period.status, period.reason) == ("insufficient", "Grade X has no purity limit.")


def test_overlapping_events_are_excluded_and_counted_once(make_plant):
    plant = make_plant(days=10)
    plant.event("shutdown", plant.at(5), plant.at(6))
    plant.event("shutdown", plant.at(5, 12), plant.at(6, 12))
    plant.event("calibration", plant.at(6), plant.at(7))
    result = analyze(plant.input())
    assert overlapping(result, plant.at(5), plant.at(7)) == []
    assert result.summary.operating_hours == 240 - 36
    shares = {share.id: share.hours for share in result.summary.time_shares}
    assert (shares["shutdown"], shares["calibration"]) == (36, 12)


def test_an_event_past_the_end_of_the_data_is_cut_off(make_plant):
    plant = make_plant(days=5)
    plant.event("shutdown", plant.at(4), plant.at(30))
    plant.event("calibration", plant.at(40), plant.at(41))
    result = analyze(plant.input())
    assert [
        (e.reason, e.start, e.end) for e in result.exclusions if e.reason in ("shutdown", "calibration")
    ] == [("shutdown", plant.at(4), plant.at(5))]
    assert result.summary.operating_hours == 96


def test_maintenance_does_not_remove_data(make_plant):
    plant = make_plant(days=2)
    plant.event("maintenance", plant.at(1), plant.at(1, 12))
    assert len(analyze(plant.input()).periods) == 6


def test_a_period_across_the_clock_change_keeps_its_length(make_plant):
    plant = make_plant(days=3, start=pd.Timestamp("2026-10-24", tz="Europe/Berlin"))
    clock_change = pd.Timestamp("2026-10-25 01:00", tz="UTC")
    period = period_at(analyze(plant.input()), clock_change)
    assert hours(period) == 8
    assert period.metrics["steam_t"] == pytest.approx(8 * period.metrics["steam_flow"])


def test_a_missing_required_tag_excludes_the_time_and_says_which_tag(make_plant):
    plant = make_plant(days=4)
    plant.set("steam_flow", np.nan, plant.at(2), plant.at(2, 12))
    result = analyze(plant.input())
    assert overlapping(result, plant.at(2), plant.at(2, 12)) == []
    [exclusion] = [e for e in result.exclusions if e.reason == "bad_data"]
    assert exclusion.label == "No good data: Reboiler steam flow"
    assert (exclusion.start, exclusion.end) == (plant.at(2), plant.at(2, 12))


def test_a_missing_optional_tag_does_not_remove_the_period(make_plant):
    plant = make_plant(days=4)
    plant.set("reflux_flow", np.nan, plant.at(2), plant.at(3))
    period = period_at(analyze(plant.input()), plant.at(2, 12))
    assert period.metrics["reflux_flow"] is None
    assert period.metrics["reflux_ratio"] is None
    assert period.metrics["specific_steam"] == pytest.approx(1.1, rel=0.05)


def test_specific_steam_balance_and_reflux_ratio_by_hand(quiet_plant):
    plant = quiet_plant(days=2)
    for meaning, value in {
        "feed_flow": 10.0,
        "distillate_flow": 4.0,
        "bottoms_flow": 5.8,
        "steam_flow": 5.0,
        "reflux_flow": 6.0,
    }.items():
        plant.scale(meaning, value / plant.readings[meaning].mean(), plant.at(0), plant.at(2))
    metrics = analyze(plant.input()).periods[0].metrics
    assert metrics["steam_t"] == pytest.approx(5.0 * 8, rel=1e-4)
    assert metrics["product_t"] == pytest.approx(4.0 * 8, rel=1e-4)
    assert metrics["specific_steam"] == pytest.approx(40 / 32, rel=1e-4)
    assert metrics["balance_error_pct"] == pytest.approx((10 - 4 - 5.8) / 10 * 100, rel=1e-2)
    assert metrics["reflux_ratio"] == pytest.approx(6 / 4, rel=1e-4)


def test_more_product_than_feed_is_a_negative_balance_error(make_plant):
    plant = make_plant(days=3)
    plant.scale("bottoms_flow", 1.1, plant.at(1, 1), plant.at(2, 1))
    result = analyze(plant.input())
    # (10 - 4 - 6.6) / 10 = -6 % in three periods in a row
    assert [b.error_pct for b in result.balance if not b.ok] == pytest.approx([-6, -6, -6], abs=0.01)
    [issue] = [i for i in result.issues if i.kind == "balance"]
    assert (issue.start, issue.end, issue.count) == (plant.at(1, 1), plant.at(2, 1), 3)
    assert {p.status for p in overlapping(result, plant.at(1, 1), plant.at(2, 1))} == {"excluded"}


NO_PURITY = "No valid laboratory result for product purity in this period."


def test_a_laboratory_result_joins_the_period_of_its_corrected_sample_time(make_plant):
    plant = make_plant(days=2)
    # No sample from the last half of period 0 to the start of period 3, except one just after period 1.
    until = plant.period_start(3) + pd.Timedelta("1min")
    plant.drop_lab("distillate_purity", plant.period_start(0) + pd.Timedelta("4h"), until)
    sample_time = plant.period_start(2) + pd.Timedelta("10min")
    plant.add_lab("distillate_purity", sample_time, 99.9)

    without_lag = analyze(plant.input()).periods
    assert without_lag[1].reason == NO_PURITY  # a result never applies to the time before its sample
    assert without_lag[2].metrics["distillate_purity"] == 99.9

    with_lag = analyze(plant.input(lab_lag_minutes=20)).periods
    assert with_lag[1].metrics["distillate_purity"] == 99.9
    # It describes the column 10 min before period 2, so it is still valid in the middle of that period.
    assert with_lag[2].metrics["distillate_purity"] == 99.9
    assert with_lag[2].purity_sampled_at == sample_time


def test_the_own_samples_of_a_period_come_before_an_earlier_one(make_plant):
    plant = make_plant(days=2)
    plant.set_lab("distillate_purity", 99.9, plant.at(0), plant.period_start(2))
    assert analyze(plant.input()).periods[2].metrics["distillate_purity"] < 99.8


def test_a_result_that_is_too_old_gives_no_quality(make_plant):
    plant = make_plant(days=2)
    plant.drop_lab("distillate_purity", plant.period_start(1) + pd.Timedelta("1h"), plant.at(2))
    period = analyze(plant.input()).periods[2]
    # The last sample is at the start of period 1: 12 h before the middle of period 2.
    assert (period.status, period.reason) == ("insufficient", NO_PURITY)
    assert (period.off_spec_share, period.purity_sampled_at) == (None, None)


@pytest.mark.parametrize(("type", "grade"), [("shutdown", None), ("grade_change", "B")])
@pytest.mark.parametrize("sample_hour", [-1, 0.5], ids=["before the event", "during the event"])
def test_a_result_is_never_carried_across_a_restart(make_plant, type, grade, sample_hour):
    plant = make_plant(days=2)
    plant.drop_lab("distillate_purity", plant.at(0, 20), plant.at(2))
    plant.add_lab("distillate_purity", plant.at(1, sample_hour), 99.9)
    after = plant.at(1, 2.5)
    assert period_at(analyze(plant.input()), after).metrics["distillate_purity"] == 99.9
    plant.event(type, plant.at(1), plant.at(1, 1), grade)
    assert period_at(analyze(plant.input()), after).reason == NO_PURITY


def test_a_sample_at_the_boundary_joins_only_the_period_that_starts(make_plant):
    plant = make_plant(days=2)
    plant.set_lab(
        "distillate_purity", 99.9, plant.period_start(1), plant.period_start(1) + pd.Timedelta("1min")
    )
    periods = analyze(plant.input()).periods
    assert periods[0].metrics["distillate_purity"] < 99.8
    assert periods[1].metrics["distillate_purity"] > 99.78


def test_repeated_samples_of_one_time_are_averaged(make_plant):
    plant = make_plant(days=2)
    start = plant.period_start(1)
    plant.drop_lab("distillate_purity", start, plant.period_start(2))
    for purity in (99.4, 99.8):
        plant.add_lab("distillate_purity", start + pd.Timedelta("2h"), purity)
    period = analyze(plant.input()).periods[1]
    assert period.metrics["distillate_purity"] == pytest.approx(99.6)
    assert period.off_spec_share == 0  # the mean of 99.4 and 99.8 is above the limit of 99.5


def test_no_product_gives_no_result(make_plant):
    plant = make_plant(days=6)
    start, end = plant.period_start(12), plant.period_start(13)
    plant.set("distillate_flow", 0.0, start, end)
    plant.scale("bottoms_flow", 10 / 6, start, end)
    period = analyze(plant.input()).periods[12]
    assert (period.status, period.metrics["specific_steam"]) == ("insufficient", None)
    assert period.reason == "Only 0.0 t of product. The limit is 1.0 t."


def test_negative_product_flow_is_bad_data(make_plant):
    plant = make_plant(days=6)
    plant.set("distillate_flow", -0.5, plant.at(4), plant.at(5))
    result = analyze(plant.input())
    assert overlapping(result, plant.at(4), plant.at(5)) == []
    assert {i.meaning for i in result.issues if i.kind == "impossible"} == {"distillate_flow"}


def test_hours_without_feed_are_excluded_with_a_reason(make_plant):
    """At total reflux the steam runs, but there is no feed and no product."""
    plant = make_plant(days=8)
    for flow in ("feed_flow", "distillate_flow", "bottoms_flow"):
        plant.set(flow, 0.0, plant.at(4), plant.at(5))
    result = analyze(plant.input())
    assert overlapping(result, plant.at(4), plant.at(5)) == []
    assert result.deviations == ()
    assert next(p for p in result.periods if p.start > plant.at(4)).start == plant.at(5, 1)
    [exclusion] = [e for e in result.exclusions if e.reason == "no_feed"]
    assert (exclusion.label, exclusion.start, exclusion.end) == ("No feed flow", plant.at(4), plant.at(5))
    sentence = "Feed flow is zero for 24.0 h without a shutdown event. Add an event if the column was down."
    assert sentence in result.summary.limits


def test_a_marked_shutdown_needs_no_warning_about_the_feed(make_plant):
    plant = make_plant(days=8)
    plant.set("feed_flow", 0.0, plant.at(4), plant.at(5))
    plant.event("shutdown", plant.at(4), plant.at(5))
    result = analyze(plant.input())
    assert "no_feed" not in {e.reason for e in result.exclusions}
    assert not any("Feed flow is zero" in sentence for sentence in result.summary.limits)


def dead_steam_times(result):
    return [(e.reason, e.start, e.end) for e in result.exclusions if e.label == "Reboiler steam flow is zero"]


def test_a_steam_meter_that_is_dead_all_the_time_gives_no_result(make_plant):
    plant = make_plant(days=12)
    plant.readings["steam_flow"] = 0.0
    result = analyze(plant.input())
    assert {(p.status, p.expected) for p in result.periods} == {("excluded", None)}
    assert result.deviations == ()
    assert dead_steam_times(result) == [("bad_data", result.periods[0].start, plant.at(12))]
    # Without steam there is no duty either, but the steam conditions are fine.
    assert not any("do not fit together" in sentence for sentence in result.summary.limits)


def test_a_steam_meter_that_is_dead_for_two_days_changes_only_those_days(quiet_plant):
    plant = quiet_plant(days=16)
    healthy = analyze(plant.input()).periods
    start, end = plant.at(10), plant.at(12)
    plant.set("steam_flow", 0.0, start, end)
    result = analyze(plant.input())
    # The meter dies 1 h before the first of these periods ends, and works again 1 h before the last one ends.
    dead = {p.index for p in overlapping(result, start, end)}
    assert {p.status for p in result.periods if p.index in dead} == {"excluded"}
    assert dead_steam_times(result) == [("bad_data", start, end)]
    assert result.deviations == ()
    for before, after in zip(healthy, result.periods, strict=True):
        if after.index not in dead:
            assert after.status == before.status
            assert after.expected == (before.expected and pytest.approx(before.expected, rel=1e-3))
            assert dead.isdisjoint(after.comparables)


def test_a_short_drop_to_zero_does_not_lower_specific_steam(quiet_plant):
    plant = quiet_plant()
    start = plant.period_start(28)
    plant.set("steam_flow", 0.0, start, start + pd.Timedelta("30min"))
    period = analyze(plant.input()).periods[28]
    assert (period.status, period.metrics["specific_steam"]) == ("normal", pytest.approx(1.1, rel=1e-3))


def test_duty_by_hand(make_plant):
    # Steam tables: h = 2753 kJ/kg at 4 bar and 150 degC, and h_f = 504 kJ/kg at 120 degC.
    # 4.4 t/h x 2249 kJ/kg = 9.90 GJ/h
    period = analyze(make_plant(days=2, shift_noise=0).input()).periods[0]
    assert period.metrics["duty_gj_h"] == pytest.approx(9.90, abs=0.03)


def test_steam_conditions_that_do_not_fit_give_no_duty_and_a_limit(make_plant):
    plant = make_plant(days=2)
    plant.readings["steam_temperature"] -= 60
    result = analyze(plant.input())
    assert {p.metrics["duty_gj_h"] for p in result.periods} == {None}
    assert (
        "Steam pressure and temperature do not fit together, so there is no reboiler duty."
        in result.summary.limits
    )


def test_readings_during_a_shutdown_do_not_delay_the_next_period(make_plant):
    plant = make_plant(days=5)
    plant.event("shutdown", plant.at(2), plant.at(3))
    for flow in ("feed_flow", "distillate_flow", "bottoms_flow", "steam_flow"):
        plant.set(flow, 0.0, plant.at(2), plant.at(3))
    periods = analyze(plant.input()).periods
    assert next(p for p in periods if p.start > plant.at(2)).start == plant.at(3, 1)


def test_a_period_never_ends_before_its_stability_is_proven(make_plant):
    plant = make_plant(days=2)
    rules = {"window_minutes": 720, "min_period_hours": 1, "max_period_hours": 2}
    first = analyze(plant.input(rules)).periods[0]
    assert (first.start, first.end) == (plant.at(0, 10), plant.at(0, 12))


def test_a_grade_change_to_an_unknown_grade_gives_no_result(make_plant):
    plant = make_plant(days=4)
    plant.event("grade_change", plant.at(2), plant.at(2, 1))
    result = analyze(plant.input())
    assert period_at(result, plant.at(3)).reason == "The product grade is not known."
    assert [e.label for e in result.exclusions if e.reason == "grade_change"] == ["Grade change"]
