"""Sensor checks on a real plant signal. The unit is unknown, so read the values as t/h."""

from pathlib import Path

import numpy as np
import pandas as pd
import pytest

from app.engine.quality import check

EXCERPT = pd.read_csv(Path(__file__).parent / "data" / "distillate_flow_excerpt.csv", comment="#")
REPEATED_VALUE = 3.1252


def flow_issues(make_plant, values):
    times = pd.date_range("2026-05-01", periods=len(values), freq="1min", tz="UTC")
    readings = pd.DataFrame({"distillate_flow": np.asarray(values, dtype=float)}, index=times)
    return check(make_plant(days=1).input(readings=readings, kind="quality")).issues


def part(name):
    return EXCERPT.flow[EXCERPT.part == name].to_numpy()


def test_a_healthy_signal_that_repeats_for_two_hours_is_not_stuck(make_plant):
    assert (part("repeat") == REPEATED_VALUE).sum() == 125
    assert flow_issues(make_plant, part("repeat")) == ()


def test_three_hours_without_flow_is_not_stuck(make_plant):
    assert (part("zero") == 0).sum() > 180
    assert flow_issues(make_plant, part("zero")) == ()


@pytest.mark.parametrize(("readings", "stuck"), [(180, 0), (181, 1)])
def test_the_same_signal_is_stuck_after_three_hours(make_plant, readings, stuck):
    values = np.concatenate([part("repeat")[:9], np.full(readings, REPEATED_VALUE), part("repeat")[-10:]])
    assert [(i.kind, i.count) for i in flow_issues(make_plant, values)] == [("stuck", readings)] * stuck


def test_noise_at_almost_no_flow_is_not_a_spike(make_plant):
    values = np.concatenate([part("repeat"), [0.017365, 0.28937, 0.017365], part("zero")])
    assert flow_issues(make_plant, values) == ()
