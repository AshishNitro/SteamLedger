"""Vapor-liquid equilibrium of methanol and water.

Mole fractions and mass percentages are of methanol, the light component.
Functions accept single numbers or NumPy arrays.
"""

import numpy as np

KELVIN = 273.15
METHANOL_MOLAR_MASS = 32.042  # g/mol
WATER_MOLAR_MASS = 18.015  # g/mol

# NIST WebBook, log10(P/bar) = A - B / (T/K + C).
# Methanol: Ambrose and Sprake 1970, 288 to 357 K. Water: Bridgeman and Aldrich 1964, 344 to 373 K.
# The column reaches 380 K. There both stay within 0.1 % of the CoolProp reference equations.
ANTOINE = {
    "Methanol": (5.20409, 1581.341, -33.50),
    "Water": (5.08354, 1663.125, -45.622),
}

# NRTL, 1 = methanol, 2 = water, tau = b / T.
# ChemSep parameter file in https://github.com/CalebBell/thermo (MIT licence).
NRTL_B12 = -95.13209282738782  # K
NRTL_B21 = 398.95345259688855  # K
NRTL_ALPHA = 0.2999

TEMPERATURE_TOLERANCE = 1e-7  # K
MAX_ITERATIONS = 50


def mole_fraction(wt_pct):
    methanol = wt_pct / METHANOL_MOLAR_MASS
    return methanol / (methanol + (100 - wt_pct) / WATER_MOLAR_MASS)


def mass_percent(x):
    methanol = x * METHANOL_MOLAR_MASS
    return 100 * methanol / (methanol + (1 - x) * WATER_MOLAR_MASS)


def vapor_pressure(component, celsius):
    """Vapor pressure in bar."""
    a, b, c = ANTOINE[component]
    return 10 ** (a - b / (celsius + KELVIN + c))


def activity_coefficients(x, celsius):
    kelvin = celsius + KELVIN
    tau12, tau21 = NRTL_B12 / kelvin, NRTL_B21 / kelvin
    g12, g21 = np.exp(-NRTL_ALPHA * tau12), np.exp(-NRTL_ALPHA * tau21)
    water = 1 - x
    near_methanol = x + water * g21
    near_water = water + x * g12
    methanol_term = water**2 * (tau21 * (g21 / near_methanol) ** 2 + tau12 * g12 / near_water**2)
    water_term = x**2 * (tau12 * (g12 / near_water) ** 2 + tau21 * g21 / near_methanol**2)
    return np.exp(methanol_term), np.exp(water_term)


def bubble_point(x, p_bar):
    """Return the boiling temperature in degC and the vapor mole fraction, for a liquid of mole fraction x."""
    x, p_bar = np.broadcast_arrays(np.asarray(x, dtype=float), np.asarray(p_bar, dtype=float))
    a, b, c = ANTOINE["Water"]
    celsius = 100.0 - 35.0 * x
    for _ in range(MAX_ITERATIONS):
        methanol_activity, water_activity = activity_coefficients(x, celsius)
        methanol_pressure = x * methanol_activity * vapor_pressure("Methanol", celsius)
        total = methanol_pressure + (1 - x) * water_activity * vapor_pressure("Water", celsius)
        # Newton step on ln(P). Both components have nearly the slope of water.
        slope = np.log(10) * b / (celsius + KELVIN + c) ** 2
        step = np.log(p_bar / total) / slope
        if np.max(np.abs(step)) < TEMPERATURE_TOLERANCE:
            return celsius[()], (methanol_pressure / total)[()]
        celsius = celsius + step
    raise RuntimeError("The bubble point calculation did not converge.")
