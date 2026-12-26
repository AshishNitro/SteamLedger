"""Random disturbances and measurement errors. Every size is chosen for the demo."""

import numpy as np
from scipy.signal import lfilter

SAMPLES_PER_HOUR = 12
OPEN_THERMOCOUPLE = 9999.0  # degC, typical reading of a broken sensor
TRANSMITTER_FAULT = -250.0  # kg/h, below the zero of a flow meter


def slow_drift(
    rng: np.random.Generator, size: int, deviation: float, hours: float, per_hour: int = 1
) -> np.ndarray:
    """Wandering value with this standard deviation that forgets its past over this many hours."""
    memory = np.exp(-1 / (hours * per_hour))
    shocks = rng.normal(0, deviation * np.sqrt(1 - memory**2), size)
    start = rng.normal(0, deviation)
    drift, _ = lfilter([1], [1, -memory], shocks, zi=[memory * start])
    return drift


def lag(values: np.ndarray, minutes: float) -> np.ndarray:
    """First-order response to a changing input, on the 5-minute grid."""
    memory = np.exp(-60 / SAMPLES_PER_HOUR / minutes)
    lagged, _ = lfilter([1 - memory], [1, -memory], values, zi=[memory * values[0]])
    return lagged


def flow_meter(rng: np.random.Generator, true_flow: np.ndarray, drift: float) -> np.ndarray:
    """Relative noise plus slow drift. The meter shows zero below 2 % of its usual flow."""
    noise = rng.normal(0, 0.006, true_flow.size) + slow_drift(
        rng, true_flow.size, drift, 100, SAMPLES_PER_HOUR
    )
    return np.where(true_flow < 0.02 * np.median(true_flow), 0.0, true_flow * (1 + noise))
