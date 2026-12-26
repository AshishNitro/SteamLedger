"""The test cases that the process engineer decided on 25 December 2026, for several seeds."""

import numpy as np
import pandas as pd
import pytest

from app.simulator.column import solve
from app.simulator.plant import _inputs, _operating_conditions, _with_problems
from app.simulator.schedule import build_schedule

FEED, STEAM, FEED_T = "FI-2101.PV", "FI-2110.PV", "TI-2109.PV"
DAY = pd.Timedelta(days=1)


def of_kind(plant, kind):
    found = [p for p in plant.answer_key if p.kind == kind]
    return sorted(found, key=lambda p: p.steam_increase_pct)


def purity_limit(plant, time):
    grade = plant.column.initial_grade
    for event in plant.events:
        if event.type == "grade_change" and event.start <= time:
            grade = event.grade
    return next(g.min_purity for g in plant.column.grades if g.name == grade)


def longest_off_spec_run(plant, planted):
    purity = plant.lab[plant.lab["test"] == "Methanol in distillate"].set_index("sample_time")["value"]
    below = purity[planted.start : planted.end] < purity_limit(plant, planted.start)
    return below.groupby((~below).cumsum()).sum().max()


def steam_per_feed(plant, start, end):
    section = plant.readings.loc[start:end, [STEAM, FEED]].where(plant.readings[STEAM] > 0)
    return section[STEAM].median() / section[FEED].median()


def test_plants_one_of_each_kind_and_three_leaks(any_plant):
    kinds = sorted(p.kind for p in any_plant.answer_key)
    assert kinds == ["excess_reflux", "flooding", "preheater_fouling", *["trap_leak"] * 3, "weak_feed"]


def test_leaks_cover_the_bands_of_the_engineer(any_plant):
    small, medium, large = of_kind(any_plant, "trap_leak")
    assert 1.5 < small.steam_increase_pct < 3
    assert 3 <= medium.steam_increase_pct < 5
    assert 5 <= large.steam_increase_pct < 9
    assert 6 * DAY <= medium.end - medium.start <= 12 * DAY


def test_hard_means_a_true_increase_below_3_percent(any_plant):
    for planted in any_plant.answer_key:
        assert planted.hard == (planted.steam_increase_pct < 3)


def test_problems_leave_room_for_normal_operation(any_plant):
    in_order = sorted(any_plant.answer_key, key=lambda p: p.start)
    assert in_order[0].start - any_plant.readings.index[0] >= 42 * DAY
    for earlier, later in zip(in_order, in_order[1:], strict=False):
        assert later.start - earlier.end >= 4 * DAY
    for event in any_plant.events:
        if event.type == "shutdown":
            assert all(event.end < p.start or event.start > p.end for p in any_plant.answer_key)


def test_preheater_fouls_for_weeks_and_recovers_after_cleaning(any_plant):
    (fouling,) = of_kind(any_plant, "preheater_fouling")
    (cleaning,) = [e for e in any_plant.events if e.description == "Feed preheater cleaned"]
    assert cleaning.type == "maintenance"
    assert 14 * DAY <= cleaning.start - fouling.start <= 28 * DAY
    assert fouling.end - cleaning.end == DAY

    temperature = any_plant.readings[FEED_T].where(any_plant.readings[FEED_T] < 1000)
    before = temperature[fouling.start - 2 * DAY : fouling.start].median()
    fouled = temperature[cleaning.start - DAY : cleaning.start].median()
    after = temperature[fouling.end : fouling.end + 2 * DAY].median()
    # Weather and upstream drift move this temperature by several degrees within weeks.
    assert fouled < before - 12
    assert after > fouled + 12

    halfway = cleaning.end + DAY / 2
    recovering = temperature[halfway - DAY / 12 : halfway + DAY / 12].median()
    assert fouled + 4 < recovering < after - 4


def test_log_does_not_name_the_fouling_before_the_cleaning(any_plant):
    (fouling,) = of_kind(any_plant, "preheater_fouling")
    (cleaning,) = [e for e in any_plant.events if e.description == "Feed preheater cleaned"]
    during = [e for e in any_plant.events if fouling.start <= e.start < cleaning.start]
    assert not any("preheater" in e.description.lower() for e in during)


@pytest.mark.parametrize("seed", [1, 2, 3, 4])
def test_fouled_preheater_ends_at_6_to_9_percent_more_steam(seed):
    rng = np.random.default_rng(seed)
    schedule = build_schedule(rng)
    conditions = _operating_conditions(rng, schedule)
    fouling = next(p for p in schedule.problems if p.kind == "preheater_fouling")
    cleaning = next(e for e in schedule.events if e.description == "Feed preheater cleaned")
    last_day = (conditions.index > cleaning.start - DAY) & (conditions.index <= cleaning.start)
    fouled = solve(_with_problems(conditions, (fouling,))).steam_t_h[last_day].sum()
    clean = solve(_inputs(conditions)).steam_t_h[last_day].sum()
    assert 6 <= 100 * (fouled / clean - 1) <= 9


def test_flooding_is_off_spec_with_high_steam(any_plant):
    (flooding,) = of_kind(any_plant, "flooding")
    assert flooding.off_spec
    assert longest_off_spec_run(any_plant, flooding) >= 2
    assert flooding.steam_increase_pct > 5


def test_weak_feed_is_off_spec_without_high_steam(any_plant):
    (weak_feed,) = of_kind(any_plant, "weak_feed")
    assert weak_feed.off_spec
    assert weak_feed.end - weak_feed.start < DAY
    assert longest_off_spec_run(any_plant, weak_feed) >= 2
    assert weak_feed.steam_increase_pct < 0
    during = steam_per_feed(any_plant, weak_feed.start, weak_feed.end)
    assert during < steam_per_feed(any_plant, weak_feed.start - 2 * DAY, weak_feed.start) * 1.02


def test_other_problems_stay_on_spec(any_plant):
    for planted in any_plant.answer_key:
        assert planted.off_spec == (planted.kind in {"flooding", "weak_feed"})
