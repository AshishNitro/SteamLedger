import pandas as pd
import pytest

from app.engine.pipeline import analyze


def test_a_known_problem_is_found_with_its_time_and_size(make_plant):
    plant = make_plant(days=40)
    start, end = plant.at(25), plant.at(29)
    plant.scale("steam_flow", 1.08, start, end)
    [deviation] = analyze(plant.input()).deviations
    one_period = pd.Timedelta("8h")
    assert abs(deviation.start - start) <= one_period
    assert abs(deviation.end - end) <= one_period
    assert deviation.excess_pct == pytest.approx(8, abs=1)
    # 96 h x 4.4 t/h x 8 % = 33.8 t. A baseline error of 1 % over 422 t of steam would be 4 t.
    assert deviation.excess_steam_t == pytest.approx(33.8, abs=4)


@pytest.mark.parametrize("seed", [1, 2, 3])
def test_the_same_plant_without_a_problem_has_no_deviation(make_plant, seed):
    assert analyze(make_plant(days=40, seed=seed).input()).deviations == ()


def test_excess_steam_and_value_by_hand(quiet_plant):
    plant = quiet_plant()
    plant.set_specific_steam(1.21, 30, 31)
    result = analyze(plant.input(steam_cost_per_t=30))
    [deviation] = result.deviations
    product_t = 2 * 8 * 4.0
    assert (deviation.periods, deviation.hours) == ((30, 31), 16)
    assert deviation.specific_steam == pytest.approx(1.21, rel=1e-4)
    assert deviation.expected == pytest.approx(1.10, rel=1e-4)
    assert deviation.excess_pct == pytest.approx(10, rel=1e-3)
    assert deviation.excess_steam_t == pytest.approx((1.21 - 1.10) * product_t, rel=1e-3)
    assert deviation.excess_steam_low_t == pytest.approx((1.21 - 1.10 * 1.025) * product_t, rel=1e-3)
    assert deviation.excess_steam_high_t == pytest.approx((1.21 - 1.10 * 0.975) * product_t, rel=1e-3)
    assert deviation.estimated_value == pytest.approx(0.11 * product_t * 30, rel=1e-3)
    assert result.summary.excess_steam_t == deviation.excess_steam_t
    assert [p.index for p in result.periods if p.deviation == 0] == [30, 31]


def test_periods_of_unequal_length_are_weighted_by_product(quiet_plant):
    plant = quiet_plant()
    plant.event("shutdown", plant.period_start(31) + pd.Timedelta("4h"), plant.period_start(32))
    plant.set_specific_steam(1.20, 30)
    plant.set_specific_steam(1.32, 31)
    [deviation] = analyze(plant.input()).deviations
    # (1.20 x 32 t + 1.32 x 16 t) / 48 t
    assert deviation.specific_steam == pytest.approx(1.24, rel=1e-4)
    assert deviation.excess_pct == pytest.approx((1.24 / 1.10 - 1) * 100, rel=1e-3)


def test_no_steam_cost_gives_no_value(quiet_plant):
    plant = quiet_plant()
    plant.set_specific_steam(1.21, 30, 31)
    result = analyze(plant.input())
    assert result.deviations[0].estimated_value is None
    assert result.summary.estimated_value is None


def test_missing_results_between_high_periods_do_not_split_a_deviation(quiet_plant):
    plant = quiet_plant()
    plant.set_specific_steam(1.21, 30, 32)
    last_sample = plant.period_start(30) + pd.Timedelta("4h")
    plant.drop_lab("distillate_purity", last_sample, plant.period_start(32))
    result = analyze(plant.input())
    assert [d.periods for d in result.deviations] == [(30, 32)]
    assert (result.periods[31].status, result.periods[31].deviation) == ("insufficient", None)


@pytest.mark.parametrize("between", [1.10, 1.00], ids=["normal", "low"])
def test_a_period_that_is_not_high_splits_a_deviation(quiet_plant, between):
    plant = quiet_plant()
    plant.set_specific_steam(1.21, 28, 32)
    plant.set_specific_steam(between, 30)
    assert [d.periods for d in analyze(plant.input()).deviations] == [(28, 29), (31, 32)]


def test_a_shutdown_is_never_a_deviation(make_plant):
    plant = make_plant(days=20)
    plant.scale("steam_flow", 3, plant.at(12), plant.at(14))
    assert len(analyze(plant.input()).deviations) == 1
    plant.event("shutdown", plant.at(12), plant.at(14))
    result = analyze(plant.input())
    assert result.deviations == ()
    assert not any(p.start < plant.at(14) and p.end > plant.at(12) for p in result.periods)


def test_the_changed_measurement_is_the_first_signal(make_plant):
    plant = make_plant(days=20)
    start, end = plant.period_start(40), plant.period_start(46)
    plant.scale("steam_flow", 1.08, start, end)
    plant.readings.loc[plant.rows(start, end), "feed_temperature"] -= 12
    [deviation] = analyze(plant.input()).deviations
    first = deviation.signals[0]
    assert (first.meaning, first.direction, first.unit) == ("feed_temperature", "lower", "degC")
    assert first.actual == pytest.approx(53, abs=0.2)
    assert first.comparable_median == pytest.approx(65, abs=0.2)
    assert first.comparable_low < 65 < first.comparable_high
    assert first.text == (
        "Feed temperature is 12.0 degC lower than in comparable periods. "
        "This may be contributing to the higher steam use."
    )


def test_a_change_that_would_lower_steam_use_is_not_called_contributing(make_plant):
    plant = make_plant(days=20)
    start, end = plant.period_start(40), plant.period_start(46)
    plant.scale("steam_flow", 1.08, start, end)
    plant.readings.loc[plant.rows(start, end), "feed_temperature"] += 12
    [deviation] = analyze(plant.input()).deviations
    text = next(s.text for s in deviation.signals if s.meaning == "feed_temperature")
    assert text == "Feed temperature is 12.0 degC higher than in comparable periods."


def test_duty_is_the_last_signal_because_it_repeats_steam(make_plant):
    plant = make_plant(days=20)
    plant.scale("steam_flow", 1.08, plant.period_start(40), plant.period_start(46))
    signals = analyze(plant.input()).deviations[0].signals
    assert signals[-1].meaning == "duty_gj_h"
    assert signals[-1].text.endswith("Duty is calculated from steam flow, so it rises with steam use.")


def test_unchanged_measurements_are_called_similar(make_plant):
    plant = make_plant(days=20)
    plant.scale("steam_flow", 1.08, plant.period_start(40), plant.period_start(46))
    [deviation] = analyze(plant.input()).deviations
    assert [c.meaning for c in deviation.conditions] == [
        "feed_flow",
        "column_pressure",
        "feed_composition",
        "distillate_purity",
    ]
    reflux = next(s for s in deviation.signals if s.meaning == "reflux_ratio")
    assert reflux.actual == pytest.approx(4.8 / 4.0, rel=0.002)
    assert (reflux.direction, reflux.text) == ("similar", "Reflux ratio is similar to comparable periods.")


def test_an_unmeasured_tag_gives_no_signal(make_plant):
    plant = make_plant(days=20)
    plant.scale("steam_flow", 1.08, plant.period_start(40), plant.period_start(46))
    plant.readings = plant.readings.drop(columns="reflux_flow")
    result = analyze(plant.input())
    assert "reflux_ratio" not in {s.meaning for s in result.deviations[0].signals}
    assert "Reflux flow is not measured, so excess reflux cannot be checked." in result.summary.limits


def test_a_tiny_change_of_a_steady_sensor_does_not_outrank_a_real_one(make_plant):
    plant = make_plant(days=20)
    start, end = plant.period_start(40), plant.period_start(46)
    plant.scale("steam_flow", 1.08, start, end)
    plant.readings.loc[plant.rows(start, end), "feed_temperature"] -= 12
    steady = 120 + (plant.readings["condensate_temperature"] - 120) / 1000
    plant.readings["condensate_temperature"] = steady + 0.05 * plant.rows(start, end)
    signals = analyze(plant.input()).deviations[0].signals
    assert [(s.meaning, s.direction) for s in signals[:2]] == [
        ("feed_temperature", "lower"),
        ("condensate_temperature", "higher"),
    ]


@pytest.mark.parametrize(("first_measured", "has_signal"), [(33, False), (32, True)])
def test_a_tag_with_little_history_gives_no_signal(make_plant, first_measured, has_signal):
    plant = make_plant(days=20)
    plant.scale("steam_flow", 1.08, plant.period_start(40), plant.period_start(46))
    plant.set("reflux_flow", float("nan"), plant.at(0), plant.period_start(first_measured))
    signals = analyze(plant.input()).deviations[0].signals
    assert ("reflux_ratio" in {s.meaning for s in signals}) == has_signal


def test_a_deviation_ends_at_a_grade_change(quiet_plant):
    plant = quiet_plant(days=24)
    plant.event("grade_change", plant.period_start(30), plant.period_start(30), "B")
    plant.event("grade_change", plant.period_start(50), plant.period_start(50), "A")
    plant.scale("steam_flow", 1.10, plant.period_start(48), plant.period_start(53))
    deviations = analyze(plant.input()).deviations
    assert [(d.grade, d.purity_limit) for d in deviations] == [("B", 99.6), ("A", 99.5)]
