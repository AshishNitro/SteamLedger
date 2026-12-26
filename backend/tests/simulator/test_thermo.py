import CoolProp.CoolProp as CP
import numpy as np
import pytest

from app.simulator.thermo import bubble_point, mass_percent, mole_fraction, vapor_pressure

# Methanol-water at 1.0 atm: temperature in degC, methanol mole fraction in liquid and in vapor.
# Gmehling and Onken, Vapor-Liquid Equilibrium Data Collection, DECHEMA, vol. 1, p. 60 (1977),
# reproduced at https://duncan.cbe.cornell.edu/Graphs/Chp4graphs/4-19.pdf
PUBLISHED = np.array([
    (96.9, 0.020, 0.121), (92.2, 0.053, 0.275), (86.9, 0.108, 0.440), (82.0, 0.191, 0.572),
    (78.1, 0.294, 0.666), (75.3, 0.402, 0.734), (73.2, 0.502, 0.785), (70.9, 0.624, 0.835),
    (68.1, 0.790, 0.910), (65.7, 0.938, 0.971),
])  # fmt: skip
ATMOSPHERE_BAR = 1.01325


def test_bubble_point_matches_published_equilibrium():
    temperature, liquid, vapor = PUBLISHED.T
    calculated_temperature, calculated_vapor = bubble_point(liquid, ATMOSPHERE_BAR)
    temperature_error = np.abs(calculated_temperature - temperature)
    vapor_error = np.abs(calculated_vapor - vapor)
    assert temperature_error.max() < 0.6
    assert temperature_error.mean() < 0.3
    assert vapor_error.max() < 0.02
    assert vapor_error.mean() < 0.008


@pytest.mark.parametrize(("liquid", "boiling_point"), [(0.0, 100.0), (1.0, 64.7)])
def test_pure_components_boil_at_their_normal_boiling_points(liquid, boiling_point):
    temperature, vapor = bubble_point(liquid, ATMOSPHERE_BAR)
    assert temperature == pytest.approx(boiling_point, abs=0.2)
    assert vapor == pytest.approx(liquid)


@pytest.mark.parametrize("component", ["Methanol", "Water"])
def test_vapor_pressure_agrees_with_the_reference_equation_of_state(component):
    # 107 degC is the hottest bottoms temperature the simulated column reaches.
    for celsius in (64.0, 80.0, 100.0, 107.0):
        reference = CP.PropsSI("P", "T", celsius + 273.15, "Q", 0, component) / 1e5
        assert vapor_pressure(component, celsius) == pytest.approx(reference, rel=0.005)


def test_higher_pressure_raises_the_bubble_point():
    low, _ = bubble_point(0.3, 1.0)
    high, _ = bubble_point(0.3, 1.3)
    assert 5 < high - low < 10


def test_mass_and_mole_conversion():
    # 40 g methanol / 32.04 g/mol = 1.248 mol, 60 g water / 18.02 g/mol = 3.330 mol
    assert mole_fraction(40.0) == pytest.approx(1.248 / (1.248 + 3.330), abs=1e-3)
    assert mass_percent(mole_fraction(99.85)) == pytest.approx(99.85)
