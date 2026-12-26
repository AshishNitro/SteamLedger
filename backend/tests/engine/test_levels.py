"""When high steam becomes a deviation, how urgent it is, and what the engineer is asked to check."""

import numpy as np
import pandas as pd
import pytest

from app.engine.pipeline import analyze


def analyze_increase(plant, increase_pct, **changes):
    """Raise steam for periods 28 to 30, and change other measurements by a fixed amount."""
    plant.set_specific_steam(1.1 * (1 + increase_pct / 100), 28, 30)
    rows = plant.rows(plant.period_start(28), plant.period_start(31))
    for meaning, change in changes.items():
        plant.readings.loc[rows, meaning] += change
    return analyze(plant.input(steam_cost_per_t=30))


def test_a_small_increase_stays_visible_but_is_no_deviation(quiet_plant):
    result = analyze_increase(quiet_plant(), 2.9)
    assert [p.status for p in result.periods[27:32]] == ["normal", "high", "high", "high", "normal"]
    assert {p.deviation for p in result.periods} == {None}
    assert result.deviations == ()


@pytest.mark.parametrize(
    ("increase_pct", "level", "reason"),
    [
        (3.1, "watch", "Steam is 3.1 % higher. That is below the investigate limit of 5 %."),
        (4.9, "watch", "Steam is 4.9 % higher. That is below the investigate limit of 5 %."),
        (5.1, "investigate", "Steam is 5.1 % higher. The investigate limit is 5 %."),
    ],
)
def test_the_level_follows_the_increase(quiet_plant, increase_pct, level, reason):
    [deviation] = analyze_increase(quiet_plant(), increase_pct).deviations
    assert (deviation.level, deviation.level_reason) == (level, reason)
    assert (deviation.kind, deviation.basis) == ("high_steam", "product")


@pytest.mark.parametrize(
    ("meaning", "change", "name", "check"),
    [
        (
            "feed_temperature",
            -12,
            "feed temperature",
            "Feed temperature may be contributing. Check the feed preheater and its operating conditions.",
        ),
        (
            "condensate_temperature",
            8,
            "condensate temperature",
            "Possible steam loss. Check the steam traps.",
        ),
        (
            "reflux_flow",
            0.6,
            "reflux ratio",
            "Reflux may be contributing. Compare the reflux setting with the purity that is needed.",
        ),
        (
            "column_dp",
            12,
            "column pressure drop",
            "Column hydraulics may be contributing. Check the pressure drop at this feed and reflux.",
        ),
    ],
)
def test_supporting_evidence_raises_the_level_and_gives_a_check(quiet_plant, meaning, change, name, check):
    [deviation] = analyze_increase(quiet_plant(), 4, **{meaning: change}).deviations
    assert deviation.level == "investigate"
    assert deviation.level_reason == (
        "Steam is 4.0 % higher. That is below the investigate limit of 5 %, "
        f"but other measurements support it: {name}."
    )
    assert deviation.checks == (check,)


@pytest.mark.parametrize(
    ("meaning", "change"),
    [
        ("feed_temperature", 12),
        ("condensate_temperature", -8),
        ("reflux_flow", -0.6),
        ("column_dp", -12),
        ("top_temperature", 1),
        ("bottom_temperature", 5),
    ],
)
def test_a_change_that_does_not_explain_more_steam_does_not_raise_the_level(quiet_plant, meaning, change):
    [deviation] = analyze_increase(quiet_plant(), 4, **{meaning: change}).deviations
    assert deviation.level == "watch"
    assert deviation.checks == (
        "No other measurement explains the increase. Check the steam meter, then look for possible losses.",
    )


def test_checks_are_in_the_order_of_the_evidence(quiet_plant):
    [deviation] = analyze_increase(quiet_plant(), 6, feed_temperature=-12, column_dp=12).deviations
    supporting = [s.meaning for s in deviation.signals if s.meaning in ("feed_temperature", "column_dp")]
    first_words = {"feed_temperature": "Feed temperature", "column_dp": "Column hydraulics"}
    assert [check.split(" may")[0] for check in deviation.checks] == [first_words[m] for m in supporting]


def test_only_the_level_investigate_counts_in_the_totals(quiet_plant):
    plant = quiet_plant()
    plant.set_specific_steam(1.1 * 1.04, 27, 28)
    plant.set_specific_steam(1.1 * 1.10, 31, 32)
    result = analyze(plant.input(steam_cost_per_t=30))
    watch, investigate = result.deviations
    assert (watch.level, investigate.level) == ("watch", "investigate")
    assert (result.summary.watch_items, result.summary.deviations) == (1, 1)
    # 10 % of 1.1 t/t over 2 periods x 8 h x 4 t/h
    assert result.summary.excess_steam_t == pytest.approx(0.11 * 64, rel=1e-3)
    assert result.summary.estimated_value == pytest.approx(0.11 * 64 * 30, rel=1e-3)
    assert watch.excess_steam_t == pytest.approx(0.044 * 64, rel=2e-3)


def test_no_text_names_a_cause(quiet_plant):
    changes = {"feed_temperature": -12, "condensate_temperature": 8, "reflux_flow": 0.6, "column_dp": 12}
    [deviation] = analyze_increase(quiet_plant(), 8, **changes).deviations
    texts = [deviation.level_reason, *deviation.checks, *(s.text for s in deviation.signals)]
    assert len(deviation.checks) == 4
    for name in ("leak", "foul", "flood", "caused", "wasted", "saving"):
        assert not [text for text in texts if name in text.lower()]


@pytest.fixture
def uneven_plant(quiet_plant):
    """Steam is 1 % low, normal, and 1 % high in turn for 60 days. The median error of a period is 1 %."""
    plant = quiet_plant(days=60)
    for number in range(180):
        plant.set_specific_steam(1.1 * (0.99, 1.00, 1.01)[number % 3], number)
    return plant


@pytest.mark.parametrize(
    ("increase_pct", "last", "found"),
    [
        (3.15, 140, True),
        (2.95, 140, False),
        (3.15, 128, False),  # only 3 days, so the mean over 6 days is 1.6 %
    ],
)
def test_a_lasting_increase_inside_the_range_of_one_period_is_watched(
    uneven_plant, increase_pct, last, found
):
    span = uneven_plant.period_start(120), uneven_plant.period_start(last + 1)
    uneven_plant.scale("steam_flow", 1 + increase_pct / 100, *span)
    result = analyze(uneven_plant.input())
    # The range of one period is 4.3 % wide after 14 spells, and 4.3 / sqrt(2) = 3.0 % over two spells.
    assert {p.status for p in result.periods[120 : last + 1]} == {"normal"}
    assert len(result.deviations) == found
    for deviation in result.deviations:
        assert deviation.level == "watch"
        assert (deviation.kind, deviation.basis) == ("high_steam", "product")
        assert deviation.level_reason.endswith("It is too small to see in one period, but it lasts.")
        # The first and last periods are up to 1 % lower than the mean, so the limits can miss two of them.
        assert 120 <= deviation.periods[0] <= 122
        assert last - 2 <= deviation.periods[-1] <= last
        assert deviation.excess_pct == pytest.approx(increase_pct, abs=0.3)


@pytest.mark.parametrize(("spread_multiplier", "found"), [(2.5, True), (2.7, False)])
def test_the_range_over_two_spells_is_narrower_by_the_square_root_of_two(
    uneven_plant, spread_multiplier, found
):
    span = uneven_plant.period_start(120), uneven_plant.period_start(141)
    uneven_plant.scale("steam_flow", 1.0315, *span)
    rules = {"watch_increase_pct": 0, "spread_multiplier": spread_multiplier}
    # The median error is 1 %. For 14 spells the t value is 2.90 and 3.20, so the range of one period is
    # 4.3 % and 4.8 %. Divided by sqrt(2) that is 3.0 % and 3.4 %, below and above the mean of 3.15 %.
    assert len(analyze(uneven_plant.input(rules)).deviations) == found


def test_a_lasting_increase_needs_results_in_both_spells(uneven_plant):
    start, end = uneven_plant.period_start(120), uneven_plant.period_start(138)
    uneven_plant.scale("steam_flow", 1.033, start, end)
    uneven_plant.event("calibration", uneven_plant.period_start(121), uneven_plant.period_start(129))
    uneven_plant.event("calibration", uneven_plant.period_start(138), uneven_plant.at(60))
    assert analyze(uneven_plant.input()).deviations == ()


def test_weak_evidence_gives_a_check_but_does_not_raise_the_level(make_plant):
    plant = make_plant(days=30, shift_noise=0)
    # The feed temperature follows a slow wave of 2 degC, so its 5 to 95 % range is about 63 to 67 degC.
    days = (plant.index - plant.at(0)) / pd.Timedelta("1D")
    plant.readings["feed_temperature"] += 2 * np.sin(2 * np.pi * days / 5)
    start, end = plant.period_start(80), plant.period_start(83)
    rows = plant.rows(start, end)
    plant.readings.loc[rows, "feed_temperature"] = 62.6 + np.resize([-0.1, 0.1], rows.sum())
    plant.scale("steam_flow", 1.04, start, end)
    [deviation] = analyze(plant.input()).deviations
    assert deviation.level == "watch"
    assert deviation.checks == (
        "Feed temperature may be contributing. Check the feed preheater and its operating conditions.",
    )
