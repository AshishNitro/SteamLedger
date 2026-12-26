import math
from dataclasses import replace

import numpy as np
import pytest

from app.simulator.column import ColumnInputs, reflux_for_purity, solve, trap_leak_t_h
from app.simulator.thermo import bubble_point, mole_fraction

BASE = ColumnInputs(
    feed_t_h=10.0,
    feed_wt_pct=40.0,
    feed_temperature_c=65.0,
    pressure_bar=1.08,
    reflux_ratio=1.25,
)

# Rounded handbook values, for checks by hand.
METHANOL_LATENT_HEAT = 1100.0  # kJ/kg near 65 degC
METHANOL_CP = 2.75  # kJ/(kg K)
WATER_CP = 4.2  # kJ/(kg K)
STEAM_TO_CONDENSATE = 2190.0  # kJ/kg, 4 bar steam at 150 degC to condensate near 134 degC


def specific_steam(state):
    return state.steam_t_h / state.distillate_t_h


def duties_by_hand(inputs, state):
    condenser = (state.reflux_ratio + 1) * state.distillate_t_h * METHANOL_LATENT_HEAT
    warm_methanol = state.distillate_t_h * METHANOL_CP * (state.top_temperature_c - inputs.feed_temperature_c)
    warm_water = state.bottoms_t_h * WATER_CP * (state.bottom_temperature_c - inputs.feed_temperature_c)
    return condenser, condenser + warm_methanol + warm_water + inputs.heat_loss_mj_h


@pytest.mark.parametrize("feed", [6.0, 8.0, 10.0, 12.0])
@pytest.mark.parametrize("composition", [35.0, 40.0, 45.0])
@pytest.mark.parametrize("pressure", [1.03, 1.12, 1.25])
@pytest.mark.parametrize("purity", [99.5, 99.85])
def test_balances_close_across_the_operating_range(feed, composition, pressure, purity):
    inputs = replace(BASE, feed_t_h=feed, feed_wt_pct=composition, pressure_bar=pressure)
    inputs = replace(inputs, reflux_ratio=reflux_for_purity(inputs, purity))
    state = solve(inputs)

    assert state.distillate_t_h + state.bottoms_t_h == pytest.approx(feed)
    methanol_out = state.distillate_t_h * state.purity_wt_pct + state.bottoms_t_h * inputs.bottoms_wt_pct
    assert methanol_out == pytest.approx(feed * composition)

    condenser, reboiler = duties_by_hand(inputs, state)
    assert state.condenser_duty_mj_h == pytest.approx(condenser, rel=0.02)
    assert state.reboiler_duty_mj_h == pytest.approx(reboiler, rel=0.02)
    assert state.steam_t_h == pytest.approx(reboiler / STEAM_TO_CONDENSATE, rel=0.03)

    assert state.reflux_ratio > state.minimum_reflux
    assert state.theoretical_stages > state.minimum_stages


def test_solves_many_states_at_once_with_the_same_answers():
    feeds = np.array([6.0, 9.0, 12.0])
    together = solve(replace(BASE, feed_t_h=feeds))
    for position, feed in enumerate(feeds):
        alone = solve(replace(BASE, feed_t_h=feed))
        assert together.steam_t_h[position] == pytest.approx(alone.steam_t_h)
        assert together.purity_wt_pct[position] == pytest.approx(alone.purity_wt_pct)


def test_minimum_reflux_agrees_with_mccabe_thiele_by_hand():
    # Saturated liquid feed: the pinch is on the vertical q-line at x = 0.2726.
    # Published 1 atm data gives y = 0.651 there, and 99.5 wt% is x = 0.9911.
    by_hand = (0.9911 - 0.651) / (0.651 - 0.2726)
    feed_bubble_point, _ = bubble_point(mole_fraction(40.0), 1.01325)
    saturated = replace(BASE, pressure_bar=1.01325, feed_temperature_c=feed_bubble_point - 0.01)
    reflux = reflux_for_purity(saturated, purity_wt_pct=99.5)
    assert solve(replace(saturated, reflux_ratio=reflux)).minimum_reflux == pytest.approx(by_hand, rel=0.03)


def test_minimum_stages_agree_with_fenske_by_hand():
    # Published data gives relative volatilities of 2.21 (x = 0.938), 4.98 (feed), and 6.74 (x = 0.020).
    volatility = (2.21 * 4.98 * 6.74) ** (1 / 3)
    inputs = replace(BASE, pressure_bar=1.01325)
    state = solve(replace(inputs, reflux_ratio=reflux_for_purity(inputs, purity_wt_pct=99.5)))
    top, bottom = mole_fraction(state.purity_wt_pct), mole_fraction(inputs.bottoms_wt_pct)
    by_hand = math.log(top / (1 - top) * (1 - bottom) / bottom) / math.log(volatility)
    assert state.minimum_stages == pytest.approx(by_hand, rel=0.05)


@pytest.mark.parametrize("reflux", [1.1, 1.25, 1.5, 2.5])
def test_stage_count_agrees_with_an_independent_fit_of_the_gilliland_chart(reflux):
    # Molokanov et al. (1972) fitted the same chart with a different equation than the simulator uses.
    state = solve(replace(BASE, reflux_ratio=reflux))
    x = (state.reflux_ratio - state.minimum_reflux) / (state.reflux_ratio + 1)
    y = 1 - math.exp((1 + 54.4 * x) / (11 + 117.2 * x) * (x - 1) / math.sqrt(x))
    by_molokanov = (state.minimum_stages + y) / (1 - y)
    assert state.theoretical_stages == pytest.approx(by_molokanov, rel=0.04)


def test_near_total_reflux_all_stages_are_minimum_stages():
    almost_no_feed = solve(replace(BASE, feed_t_h=0.02))
    assert almost_no_feed.reflux_ratio > 200
    assert almost_no_feed.minimum_stages == pytest.approx(almost_no_feed.theoretical_stages, rel=0.02)


def test_reflux_for_purity_gives_that_purity():
    reflux = reflux_for_purity(BASE, purity_wt_pct=99.7)
    assert solve(replace(BASE, reflux_ratio=reflux)).purity_wt_pct == pytest.approx(99.7, abs=0.05)


def test_more_reflux_needs_more_steam_and_gives_purer_product():
    normal, excess = solve(BASE), solve(replace(BASE, reflux_ratio=BASE.reflux_ratio * 1.15))
    assert excess.steam_t_h > normal.steam_t_h * 1.05
    assert excess.purity_wt_pct > normal.purity_wt_pct


def test_colder_feed_needs_the_extra_sensible_heat():
    colder = solve(replace(BASE, feed_temperature_c=BASE.feed_temperature_c - 20))
    feed_cp = 0.4 * METHANOL_CP + 0.6 * WATER_CP
    by_hand = BASE.feed_t_h * feed_cp * 20 / STEAM_TO_CONDENSATE
    assert colder.steam_t_h - solve(BASE).steam_t_h == pytest.approx(by_hand, rel=0.06)


def test_steam_per_degree_of_lost_preheat_agrees_with_a_real_case():
    # Alfa Laval case story, PTT Global Chemical, reported by the supplier: feed 10 degC colder and
    # 0.105 instead of 0.093 kg steam per kg feed. See knowledge-center/notes/steam-problems.md.
    # Dividing by the feed heat capacity makes the two services comparable. 2.5 is assumed for aromatics.
    real_case = (0.105 - 0.093) / 10 / 2.5
    colder = solve(replace(BASE, feed_temperature_c=BASE.feed_temperature_c - 10))
    feed_cp = 0.4 * METHANOL_CP + 0.6 * WATER_CP
    simulated = (colder.steam_t_h - solve(BASE).steam_t_h) / BASE.feed_t_h / 10 / feed_cp
    assert simulated == pytest.approx(real_case, rel=0.1)


def test_higher_purity_needs_more_steam():
    standard = solve(replace(BASE, reflux_ratio=reflux_for_purity(BASE, purity_wt_pct=99.5)))
    high = solve(replace(BASE, reflux_ratio=reflux_for_purity(BASE, purity_wt_pct=99.85)))
    assert specific_steam(high) > specific_steam(standard) * 1.02


@pytest.mark.parametrize(
    ("inch", "gauge_psi", "pound_per_hour"),
    [(1 / 8, 15, 13.7), (1 / 4, 100, 211), (3 / 8, 150, 682), (3 / 8, 300, 1303)],
)
def test_trap_leak_matches_the_doe_table(inch, gauge_psi, pound_per_hour):
    # US DOE Steam Tip Sheet #1, "Inspect and Repair Steam Traps": stuck-open trap to atmosphere.
    leak = trap_leak_t_h(orifice_mm=inch * 25.4, steam_pressure_bar=(gauge_psi + 14.696) * 0.0689476)
    assert leak == pytest.approx(pound_per_hour * 0.45359 / 1000, rel=0.01)


def test_leaking_trap_adds_live_steam_and_heats_the_condensate():
    normal, leaking = solve(BASE), solve(replace(BASE, leaking_orifice_mm=16.0))
    leak = trap_leak_t_h(16.0, BASE.steam_pressure_bar)
    assert leaking.steam_t_h - normal.steam_t_h == pytest.approx(leak, rel=0.1)
    assert leaking.condensate_temperature_c > normal.condensate_temperature_c + 3
    assert leaking.purity_wt_pct == normal.purity_wt_pct


def test_flood_fraction_agrees_with_souders_brown_by_hand():
    # 0.07 m/s capacity factor, 1.6 m diameter with 12 % downcomer, liquid 750 kg/m3, vapor at 1.08 bar.
    state = solve(BASE)
    vapor_density = 1.08e5 * 0.03204 / (8.314 * (state.top_temperature_c + 273.15))
    velocity_limit = 0.07 * math.sqrt((750 - vapor_density) / vapor_density)
    vapor_velocity = (state.reflux_ratio + 1) * state.distillate_t_h * 1000 / 3600 / vapor_density
    vapor_velocity /= math.pi / 4 * 1.6**2 * 0.88
    assert state.flood_fraction == pytest.approx(vapor_velocity / velocity_limit, rel=0.01)


def test_flooding_raises_pressure_drop_and_lowers_purity():
    normal, flooding = solve(BASE), solve(replace(BASE, capacity_factor=0.65))
    assert normal.flood_fraction < 0.85 < 0.95 < flooding.flood_fraction
    assert flooding.pressure_drop_mbar > normal.pressure_drop_mbar * 1.2
    assert flooding.purity_wt_pct < normal.purity_wt_pct


@pytest.mark.parametrize("capacity", [0.75, 0.65, 0.55])
@pytest.mark.parametrize("feed", [8.0, 12.0])
def test_deep_flooding_still_balances(capacity, feed):
    inputs = replace(BASE, feed_t_h=feed, capacity_factor=capacity)
    state = solve(inputs)
    methanol_out = state.distillate_t_h * state.purity_wt_pct + state.bottoms_t_h * inputs.bottoms_wt_pct
    assert methanol_out == pytest.approx(feed * inputs.feed_wt_pct)
    assert state.purity_wt_pct <= solve(replace(inputs, capacity_factor=1.0)).purity_wt_pct


def test_turndown_needs_more_steam_per_product():
    assert specific_steam(solve(replace(BASE, feed_t_h=5.0))) > specific_steam(solve(BASE)) * 1.1


def test_partly_vaporized_feed_is_refused():
    with pytest.raises(ValueError, match="liquid"):
        solve(replace(BASE, feed_temperature_c=95.0))
