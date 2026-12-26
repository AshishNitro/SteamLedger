"""Expected values come from steam tables at 5 bar absolute, where water boils at 151.8 degC."""

import pytest

from app.engine.steam import reboiler_duty


def test_saturated_steam_gives_its_latent_heat():
    # h_g 2748 - h_f 640 = 2108 kJ/kg
    assert reboiler_duty(1.0, 5.0, 151.8, 151.8) == pytest.approx(2.108, abs=0.004)


def test_superheated_steam_gives_more_heat():
    # h 2855 at 200 degC - h_f 640 = 2215 kJ/kg
    assert reboiler_duty(1.0, 5.0, 200.0, 151.8) == pytest.approx(2.215, abs=0.004)


@pytest.mark.parametrize(
    ("pressure", "steam", "condensate"),
    [(5.0, 100.0, 90.0), (5.0, 160.0, 170.0), (300.0, 400.0, 100.0), (0.0, 160.0, 120.0)],
    ids=["steam below saturation", "condensate above saturation", "above critical pressure", "no pressure"],
)
def test_steam_conditions_that_do_not_fit_give_no_duty(pressure, steam, condensate):
    assert reboiler_duty(1.0, pressure, steam, condensate) is None
