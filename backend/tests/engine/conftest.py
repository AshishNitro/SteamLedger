"""A small synthetic column with round numbers, so expected answers can be checked by hand."""

from dataclasses import replace

import numpy as np
import pandas as pd
import pytest

from app.engine.rules import RuleSet
from app.engine.types import AnalysisInput, Event, Grade

START = pd.Timestamp("2026-05-01 00:00", tz="UTC")


class Plant:
    """Feed 10 t/h, distillate 4 t/h, bottoms 6 t/h, and 1.1 t steam per t distillate."""

    def __init__(self, days=20, minutes=5, seed=1, noise=0.003, shift_noise=0.008, start=START):
        rng = np.random.default_rng(seed)
        self.index = pd.date_range(start, periods=int(days * 1440 / minutes), freq=f"{minutes}min")
        n = len(self.index)
        samples_per_shift = max(1, 480 // minutes)
        shift_drift = np.repeat(rng.normal(0, shift_noise, n), samples_per_shift)[:n]

        def noisy(level, share=noise):
            return level * (1 + rng.normal(0, share, n))

        feed = noisy(10.0)
        self.readings = pd.DataFrame(
            {
                "feed_flow": feed,
                "distillate_flow": feed * 0.4,
                "bottoms_flow": feed * 0.6,
                "reflux_flow": noisy(4.8),
                "steam_flow": noisy(4.4) * (1 + shift_drift),
                "column_pressure": noisy(1.1, 0.001),
                "top_temperature": 65 + rng.normal(0, 0.05, n),
                "bottom_temperature": 101 + rng.normal(0, 0.05, n),
                "feed_temperature": 65 + rng.normal(0, 0.3, n),
                "column_dp": noisy(60.0),
                "steam_pressure": noisy(4.0, 0.001),
                "steam_temperature": 150 + rng.normal(0, 0.1, n),
                "condensate_temperature": 120 + rng.normal(0, 0.2, n),
            },
            index=self.index,
        )
        times = pd.date_range(start + pd.Timedelta("1h"), self.index[-1], freq="4h")
        purity = pd.DataFrame(
            {
                "meaning": "distillate_purity",
                "sample_time": times,
                "value": 99.7 + rng.normal(0, 0.02, len(times)),
            }
        )
        composition = pd.DataFrame(
            {
                "meaning": "feed_composition",
                "sample_time": times,
                "value": 40 + rng.normal(0, 0.3, len(times)),
            }
        )
        self.lab = pd.concat([purity, composition], ignore_index=True)
        self.events = []

    def at(self, day, hour=0.0):
        return self.index[0] + pd.Timedelta(days=day, hours=hour)

    def rows(self, start, end):
        return (self.index >= start) & (self.index < end)

    def scale(self, meaning, factor, start, end):
        self.readings.loc[self.rows(start, end), meaning] *= factor

    def set(self, meaning, value, start, end):
        self.readings.loc[self.rows(start, end), meaning] = value

    def period_start(self, number):
        """Data starts at 00:00 and the first hour is settling time, so the first period starts at 01:00."""
        return self.at(0, 1 + 8 * number)

    def set_specific_steam(self, value, first, last=None):
        """Set steam so that these undisturbed 8 h periods use exactly this much steam per t distillate."""
        rows = self.rows(self.period_start(first), self.period_start((first if last is None else last) + 1))
        self.readings.loc[rows, "steam_flow"] = value * self.readings.loc[rows, "distillate_flow"]

    def event(self, type, start, end, grade=None):
        self.events.append(Event(type, start, end, grade))

    def lab_rows(self, meaning, start, end):
        return (self.lab.meaning == meaning) & (self.lab.sample_time >= start) & (self.lab.sample_time < end)

    def set_lab(self, meaning, value, start, end):
        self.lab.loc[self.lab_rows(meaning, start, end), "value"] = value

    def drop_lab(self, meaning, start, end):
        self.lab = self.lab[~self.lab_rows(meaning, start, end)].reset_index(drop=True)

    def add_lab(self, meaning, time, value):
        sample = pd.DataFrame([{"meaning": meaning, "sample_time": time, "value": value}])
        self.lab = pd.concat([self.lab, sample], ignore_index=True)

    def input(self, rules=None, **changes):
        data = AnalysisInput(
            readings=self.readings,
            lab=self.lab,
            events=tuple(self.events),
            grades=(Grade("A", 99.5), Grade("B", 99.6)),
            initial_grade="A",
            rules=RuleSet(**(rules or {})),
            tags={m: f"TAG-{m}" for m in [*self.readings.columns, *self.lab.meaning.unique()]},
        )
        return replace(data, **changes)


@pytest.fixture
def make_plant():
    return Plant


@pytest.fixture
def quiet_plant():
    """Almost no noise, and exactly 1.1 t steam per t distillate, so limits can be tested from both sides."""

    def make(days=12, **options):
        plant = Plant(days=days, noise=1e-5, shift_noise=0, **options)
        plant.readings["steam_flow"] = 1.1 * plant.readings["distillate_flow"]
        return plant

    return make
