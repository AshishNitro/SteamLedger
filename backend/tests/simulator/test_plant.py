import time

import numpy as np
import pandas as pd
import pytest

from app.engine.meanings import MEANINGS, REQUIRED
from app.simulator.plant import _sample, simulate
from app.simulator.schedule import build_schedule

FEED, DISTILLATE, BOTTOMS, REFLUX = "FI-2101.PV", "FI-2102.PV", "FI-2103.PV", "FIC-2104.PV"
STEAM, CONDENSATE_T, FEED_T, PRESSURE_DROP = "FI-2110.PV", "TI-2113.PV", "TI-2109.PV", "PDI-2106.PV"
PURITY = "Methanol in distillate"


@pytest.fixture(scope="module")
def clean(plant):
    """Readings from running time only, without the impossible values."""
    readings = plant.readings.where(plant.readings.gt(-100) & plant.readings.lt(20_000))
    for event in plant.events:
        if event.type != "maintenance":
            readings.loc[event.start : event.end + pd.Timedelta(hours=6)] = np.nan
    return readings


def problem(plant, kind):
    """The largest planted problem of this kind."""
    return max((p for p in plant.answer_key if p.kind == kind), key=lambda p: p.steam_increase_pct)


def around(clean, tag, planted):
    """Median during a problem, and in the five days before it."""
    before = clean[tag].loc[planted.start - pd.Timedelta(days=5) : planted.start]
    return clean[tag].loc[planted.start + pd.Timedelta(hours=12) : planted.end].median(), before.median()


def test_is_fast_enough_for_a_demo():
    started = time.process_time()
    simulate(seed=3)
    assert time.process_time() - started < 10


def test_covers_six_months_at_five_minutes(plant):
    index = plant.readings.index.tz_convert("Europe/Berlin")
    assert index[0] == pd.Timestamp("2026-05-01", tz="Europe/Berlin")
    assert index[-1] == pd.Timestamp("2026-10-31 23:55", tz="Europe/Berlin")
    assert set(index.to_series().diff().dropna()) == {pd.Timedelta(minutes=5)}


def test_every_tag_is_described_and_every_required_meaning_is_mapped(plant):
    assert list(plant.tag_list["tag"]) == list(plant.readings.columns)
    assert set(plant.mapping) == set(plant.readings.columns) | set(plant.lab["test"])
    assert {meaning for meaning, _ in plant.mapping.values()} >= set(REQUIRED)
    assert all(unit in MEANINGS[meaning].units for meaning, unit in plant.mapping.values())


def test_same_seed_repeats_exactly(plant):
    again = simulate(seed=1)
    pd.testing.assert_frame_equal(again.readings, plant.readings)
    pd.testing.assert_frame_equal(again.lab, plant.lab)
    assert (again.events, again.answer_key) == (plant.events, plant.answer_key)


def test_other_seed_moves_times_and_sizes(plant, other_plant):
    for mine, theirs in zip(plant.answer_key, other_plant.answer_key, strict=True):
        assert mine.start != theirs.start
        assert mine.steam_increase_pct != theirs.steam_increase_pct


def test_answer_key_for_the_trap_leak_is_what_one_orifice_can_pass(plant):
    # DOE Steam Tip Sheet #1 gives 211 lb/h through 1/4 inch at 100 psig. Scaled by area and absolute
    # pressure to the 15 to 17 mm seat of the main trap at 4 bar, that is 270 to 350 kg/h of about 4.8 t/h.
    assert 5 < problem(plant, "trap_leak").steam_increase_pct < 9


def test_measured_steam_per_product_shows_the_increase_in_the_answer_key(plant, clean):
    specific = (clean[STEAM] / clean[DISTILLATE]).rename("specific").to_frame()
    leak = problem(plant, "trap_leak")
    during, before = around(specific, "specific", leak)
    assert 100 * (during / before - 1) == pytest.approx(leak.steam_increase_pct, abs=3)


def test_each_problem_has_its_own_signature(plant, clean):
    clean = clean.assign(reflux_ratio=clean[REFLUX] / clean[DISTILLATE])

    during, before = around(clean, "reflux_ratio", problem(plant, "excess_reflux"))
    assert during > before * 1.08

    leak = problem(plant, "trap_leak")
    during, before = around(clean, CONDENSATE_T, leak)
    assert during > before + 3
    during, before = around(clean, "reflux_ratio", leak)
    assert during == pytest.approx(before, rel=0.08)

    flooding = problem(plant, "flooding")
    during, before = around(clean, PRESSURE_DROP, flooding)
    assert during > before * 1.2
    purity = plant.lab[plant.lab["test"] == PURITY].set_index("sample_time")["value"]
    assert purity[flooding.start : flooding.end].median() < 99.65, "purity falls although reflux rises"


def test_similar_operation_has_a_realistic_spread(plant, clean):
    """Scatter of specific steam that feed flow, feed composition, pressure, and grade do not explain."""
    normal = clean.copy()
    for planted in [*plant.answer_key, *(e for e in plant.events if e.type == "maintenance")]:
        normal.loc[planted.start : planted.end] = np.nan
    shifts = normal.resample("8h").mean()[normal[STEAM].resample("8h").count() > 90]
    composition = plant.lab[plant.lab["test"] == "Methanol in feed"].set_index("sample_time")["value"]
    shifts["composition"] = composition.resample("8h").mean().reindex(shifts.index)
    grades = pd.Series({e.end: e.grade for e in plant.events if e.type == "grade_change"})
    shifts["high_grade"] = (grades.reindex(shifts.index, method="ffill") == "High purity").astype(float)
    shifts = shifts.dropna()

    causes = shifts[[FEED, "composition", "PIC-2105.PV", "high_grade"]]
    design = np.column_stack([np.ones(len(shifts)), causes])
    specific = np.log(shifts[STEAM] / shifts[DISTILLATE])
    fit, *_ = np.linalg.lstsq(design, specific, rcond=None)
    residual = specific - design @ fit
    spread = 1.4826 * (residual - residual.median()).abs().median()
    assert 0.012 < spread < 0.022


def test_shutdowns_stop_the_feed_and_are_logged(plant):
    shutdowns = [e for e in plant.events if e.type == "shutdown"]
    assert len(shutdowns) == 2
    for event in shutdowns:
        middle = event.start + (event.end - event.start) / 2
        assert plant.readings.loc[middle : middle + pd.Timedelta(hours=1), FEED].eq(0).all()


def test_historian_outage_and_single_bad_values(plant):
    missing = plant.readings.isna()
    outage = missing.all(axis=1)
    assert outage.sum() > 12 * 4
    assert (missing.any(axis=1) & ~outage).sum() > 10


def test_impossible_values(plant):
    assert (plant.readings[FEED_T] > 1000).any(), "open thermocouple"
    assert (plant.readings[STEAM] < 0).any(), "negative flow"


def test_one_sensor_sticks_for_hours_while_the_column_runs(plant):
    running = plant.readings[plant.readings[FEED] > 0]
    longest = {
        tag: running[tag].groupby(running[tag].ne(running[tag].shift()).cumsum()).size().max()
        for tag in running
    }
    assert sorted(longest.values())[-1] > 12 * 8
    assert sorted(longest.values())[-2] < 12 * 2


def test_drifting_distillate_meter_breaks_the_material_balance(plant):
    feed = plant.readings[FEED].where(plant.readings[FEED] > 5) * 1000
    imbalance = (1 - (plant.readings[DISTILLATE] + plant.readings[BOTTOMS]) / feed).rolling("12h").mean()
    assert imbalance.max() > 0.02
    assert imbalance.abs().median() < 0.01


def test_laboratory_results_arrive_after_the_sample(plant):
    assert (plant.lab["result_time"] > plant.lab["sample_time"]).all()
    spacing = plant.lab.loc[plant.lab["test"] == PURITY, "sample_time"].diff().median()
    assert abs(spacing - pd.Timedelta(hours=6)) < pd.Timedelta(minutes=30)


def test_a_sample_shows_the_column_as_it_was_one_lag_earlier(plant):
    # The real column changes too slowly to reveal a wrong lag, so this signal climbs 1 wt% per minute
    # and falls back to zero every 90 minutes.
    rng = np.random.default_rng(1)
    schedule = build_schedule(rng)
    minutes = (schedule.index - schedule.index[0]) / pd.Timedelta(minutes=1)
    truth = pd.DataFrame({"distillate_purity": 99.0, "feed_composition": minutes % 90}, index=schedule.index)
    lab = _sample(rng, truth, schedule)
    feed = lab[lab["test"] == "Methanol in feed"]
    sampled = (feed["sample_time"] - schedule.index[0]) / pd.Timedelta(minutes=1)
    expected = (sampled - plant.column.lab_lag_minutes) % 90
    assert (feed["value"] - expected).abs().median() < 2.5


def test_purity_follows_the_grade(plant):
    purity = plant.lab[plant.lab["test"] == PURITY].set_index("sample_time")["value"]
    changes = [e for e in plant.events if e.type == "grade_change"]
    limits = {g.name: g.min_purity for g in plant.column.grades}
    for change, following in zip(changes, [*changes[1:], None], strict=True):
        section = purity.loc[change.end : following.start if following else None]
        assert (section > limits[change.grade]).mean() > 0.75
    assert purity.loc[changes[0].end : changes[1].start].median() > 99.85
    assert purity.loc[: changes[0].start].median() < 99.85
