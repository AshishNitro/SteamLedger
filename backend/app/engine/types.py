"""Inputs and results of the engine. Plain data, so any caller can use it.

Times are UTC pandas Timestamps. Values use the standard unit of each meaning (see meanings.py).
"""

from dataclasses import dataclass
from typing import Literal

import pandas as pd

from .rules import RuleSet

EventType = Literal["shutdown", "grade_change", "calibration", "quality_override", "maintenance"]
IssueKind = Literal["gap", "stuck", "impossible", "balance"]
PeriodStatus = Literal["normal", "high", "low", "insufficient", "excluded"]
Direction = Literal["higher", "lower", "similar"]
Basis = Literal["product", "feed"]  # what specific steam is divided by: on-spec product, or feed
DeviationKind = Literal["high_steam", "off_spec_steam"]
Level = Literal["investigate", "watch"]

# Maintenance is shown to the engineer but does not remove data.
EXCLUDING_EVENTS: frozenset[str] = frozenset({"shutdown", "grade_change", "calibration", "quality_override"})


@dataclass(frozen=True)
class Interval:
    start: pd.Timestamp
    end: pd.Timestamp


@dataclass(frozen=True)
class Event:
    type: EventType
    start: pd.Timestamp
    end: pd.Timestamp
    grade: str | None = None  # the new grade, for a grade change
    description: str = ""


@dataclass(frozen=True)
class Grade:
    name: str
    min_purity: float  # wt%


@dataclass(frozen=True)
class AnalysisInput:
    # Sorted unique UTC DatetimeIndex, one float column per historian meaning, NaN = no value.
    readings: pd.DataFrame
    lab: pd.DataFrame  # columns: meaning, sample_time (UTC), value
    events: tuple[Event, ...]
    grades: tuple[Grade, ...]
    initial_grade: str
    rules: RuleSet
    tags: dict[str, str]  # meaning -> tag name, used in messages
    lab_lag_minutes: int = 0
    steam_cost_per_t: float | None = None
    accepted: tuple[Interval, ...] = ()  # an engineer called these "false": they may join later baselines
    kind: Literal["full", "quality"] = "full"


@dataclass(frozen=True)
class QualityIssue:
    kind: IssueKind
    meaning: str | None
    tag: str | None
    start: pd.Timestamp
    end: pd.Timestamp
    count: int
    message: str


@dataclass(frozen=True)
class Exclusion:
    start: pd.Timestamp
    end: pd.Timestamp
    # shutdown, grade_change, calibration, quality_override, no_feed, bad_data, balance, unstable, too_short
    reason: str
    label: str


@dataclass(frozen=True)
class TagHealth:
    meaning: str
    tag: str
    good_share: float
    gap_hours: float
    stuck_hours: float
    impossible_count: int


@dataclass(frozen=True)
class BalancePoint:
    start: pd.Timestamp
    end: pd.Timestamp
    error_pct: float
    ok: bool


@dataclass(frozen=True)
class Period:
    index: int
    start: pd.Timestamp
    end: pd.Timestamp
    status: PeriodStatus
    reason: str | None
    grade: str | None
    # Mean of each meaning, plus: specific_steam, product_t, steam_t, balance_error_pct, reflux_ratio,
    # duty_gj_h. Every key is always present. None means that there is no value.
    metrics: dict[str, float | None]
    basis: Basis = "product"  # "feed" when all product is off-spec
    off_spec_share: float | None = None  # 0 to 1, None when the quality is unknown
    purity_sampled_at: pd.Timestamp | None = None  # newest sample used, not corrected for the laboratory lag
    expected: float | None = None
    expected_low: float | None = None
    expected_high: float | None = None
    comparables: tuple[int, ...] = ()
    deviation: int | None = None


@dataclass(frozen=True)
class Signal:
    meaning: str  # a meaning id, or reflux_ratio, or duty_gj_h
    label: str
    unit: str
    actual: float
    comparable_median: float
    comparable_low: float
    comparable_high: float
    direction: Direction
    text: str


@dataclass(frozen=True)
class Deviation:
    index: int
    kind: DeviationKind
    level: Level
    level_reason: str
    basis: Basis
    off_spec_share: float
    purity: float
    purity_limit: float
    purity_sampled_at: pd.Timestamp
    checks: tuple[str, ...]
    start: pd.Timestamp
    end: pd.Timestamp
    grade: str
    periods: tuple[int, ...]
    comparables: tuple[int, ...]
    hours: float
    specific_steam: float
    expected: float
    expected_low: float
    expected_high: float
    excess_pct: float
    excess_steam_t: float
    excess_steam_low_t: float
    excess_steam_high_t: float
    estimated_value: float | None
    conditions: tuple[Signal, ...]
    signals: tuple[Signal, ...]


@dataclass(frozen=True)
class TimeShare:
    id: str
    label: str
    hours: float
    usable: bool


@dataclass(frozen=True)
class Summary:
    data_start: pd.Timestamp
    data_end: pd.Timestamp
    operating_hours: float
    usable_share: float
    time_shares: tuple[TimeShare, ...]
    period_counts: dict[str, int]
    deviations: int  # level "investigate" only, like the two totals below
    watch_items: int
    off_spec_warnings: int  # kind "off_spec_steam", at any level
    excess_steam_t: float
    estimated_value: float | None
    range_coverage: float | None
    baseline_error_pct: float | None
    limits: tuple[str, ...]


@dataclass(frozen=True)
class AnalysisResult:
    engine_version: str
    summary: Summary
    tag_health: tuple[TagHealth, ...]
    issues: tuple[QualityIssue, ...]
    balance: tuple[BalancePoint, ...]
    exclusions: tuple[Exclusion, ...]
    periods: tuple[Period, ...]
    deviations: tuple[Deviation, ...]
