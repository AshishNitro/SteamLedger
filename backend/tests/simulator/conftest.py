from functools import cache

import pytest

from app.simulator.plant import simulate

simulated = cache(simulate)


@pytest.fixture(scope="session")
def plant():
    return simulated(1)


@pytest.fixture(scope="session")
def other_plant():
    return simulated(2)


@pytest.fixture(scope="session", params=[1, 2, 3, 4], ids=lambda seed: f"seed{seed}")
def any_plant(request):
    return simulated(request.param)
