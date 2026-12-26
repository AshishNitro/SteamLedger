"""Compare each period with similar periods that ended before it started.

On-spec operation is the reference on both bases. A period with on-spec product is compared per tonne of
on-spec product. A period with only off-spec product is compared per tonne of feed.
"""

from dataclasses import dataclass
from functools import lru_cache

import numpy as np
from scipy import stats

from .periods import EXCLUDING_CAUSES, Cause, MeasuredPeriod
from .rules import RuleSet
from .timeline import HOUR, Span
from .types import PeriodStatus

# For normally distributed values, 1.4826 x the median absolute deviation equals the standard deviation.
MAD_TO_SIGMA = 1.4826

# Weather, feed, and operating habits change over days, so periods close in time repeat the same error.
# In the simulated plants this correlation adds up to about 3 days. Errors inside one spell count as one.
SPELL = 72 * HOUR
# With two spells the t value is above 50, and the range says nothing.
FEWEST_SPELLS = 3

# How steam can change with feed composition z. Steam that boils the reflux is constant per t distillate, and
# steam that heats the feed is constant per t feed. Distillate per t feed is proportional to z, so steam per
# t distillate goes with z to a power between -1 and 0, and steam per t feed between 0 and 1.
PRODUCT_EXPONENTS, FEED_EXPONENTS = (-1, 0), (0, 1)


@dataclass(frozen=True)
class ExpectedRange:
    expected: float
    low: float
    high: float


@dataclass(frozen=True)
class ComparedPeriod:
    measured: MeasuredPeriod
    status: PeriodStatus
    cause: Cause | None
    reason: str | None
    range: ExpectedRange | None = None
    comparables: tuple[int, ...] = ()


def compare(
    periods: list[MeasuredPeriod], rules: RuleSet, accepted: list[Span], composition_is_measured: bool
) -> list[ComparedPeriod]:
    history = _History(periods, rules, composition_is_measured)
    results = []
    for number, period in enumerate(periods):
        comparables = history.similar_earlier(number)
        result = _compare_one(number, comparables, history)
        high_and_not_accepted = result.status == "high" and not _mostly_inside(period.span, accepted)
        fully_on_spec = period.cause is None and period.off_spec_share == 0
        if fully_on_spec and result.status != "excluded" and not high_and_not_accepted:
            history.add(number, comparables)
        results.append(result)
    return results


class _Baseline:
    """Expected steam per tonne on one basis, and how far earlier periods were from it."""

    def __init__(self, steam: np.ndarray, composition: np.ndarray | None, exponents: tuple[int, int]):
        self.steam, self.composition, self.exponents = steam, composition, exponents
        self.error_sizes: list[float] = []
        self.spell_starts: list[int] = []

    def expected(self, number: int, comparables: np.ndarray) -> float:
        """The median of the comparables, after a correction to the feed composition of this period."""
        steam = self.steam[comparables]
        if self.composition is None or np.ptp(self.composition[comparables]) == 0:
            return float(np.median(steam))
        composition = self.composition[comparables]
        exponent = np.clip(_median_slope(np.log(composition), np.log(steam)), *self.exponents)
        return float(np.median(steam * (self.composition[number] / composition) ** exponent))

    def add_error(self, number: int, start: int, comparables: np.ndarray) -> None:
        self.error_sizes.append(abs(self.steam[number] / self.expected(number, comparables) - 1))
        if not self.spell_starts or start - self.spell_starts[-1] >= SPELL:
            self.spell_starts.append(start)

    def half_width(self, spread_multiplier: float) -> float | None:
        """As a share of the expected value, or None while too few spells are known."""
        if len(self.spell_starts) < FEWEST_SPELLS:
            return None
        t = _t_value(spread_multiplier, len(self.spell_starts))
        return float(t * MAD_TO_SIGMA * np.median(self.error_sizes))


@lru_cache
def _t_value(spread_multiplier: float, spells: int) -> float:
    """It has the same probability as the multiplier, and it is larger when few spells are known."""
    return stats.t.ppf(stats.norm.cdf(spread_multiplier), spells - 1)


def _median_slope(x: np.ndarray, y: np.ndarray) -> float:
    """Theil-Sen slope: the median over all pairs, so one wrong laboratory result barely moves it."""
    first, second = np.triu_indices(len(x), 1)
    run = x[second] - x[first]
    differs = run != 0
    return float(np.median((y[second] - y[first])[differs] / run[differs]))


class _History:
    """Earlier on-spec periods in normal operation."""

    def __init__(self, periods: list[MeasuredPeriod], rules: RuleSet, composition_is_measured: bool):
        def column(metric: str) -> np.ndarray:
            return np.array([p.metrics[metric] for p in periods], dtype=float)

        self.periods, self.rules = periods, rules
        self.composition = column("feed_composition") if composition_is_measured else None
        self.may_be_used = np.zeros(len(periods), bool)
        self.grades = np.array([p.grade for p in periods], dtype=object)
        self.feed, self.pressure = column("feed_flow"), column("column_pressure")
        steam, distillate = column("steam_flow"), column("distillate_flow")
        per_distillate = np.divide(steam, distillate, out=np.full(len(periods), np.nan), where=distillate > 0)
        self.baselines = {
            "product": _Baseline(per_distillate, self.composition, PRODUCT_EXPONENTS),
            "feed": _Baseline(steam / self.feed, self.composition, FEED_EXPONENTS),
        }

    def add(self, number: int, comparables: np.ndarray) -> None:
        self.may_be_used[number] = True
        if len(comparables) >= self.rules.min_comparables:
            for baseline in self.baselines.values():
                baseline.add_error(number, self.periods[number].span[0], comparables)

    def similar_earlier(self, number: int) -> np.ndarray:
        conditions = [
            (self.feed, self.rules.feed_tolerance_pct / 100 * self.feed[number]),
            (self.pressure, self.rules.pressure_tolerance_pct / 100 * self.pressure[number]),
        ]
        if self.composition is not None:
            conditions.append((self.composition, self.rules.composition_tolerance))

        similar = self.may_be_used[:number] & (self.grades[:number] == self.grades[number])
        squared_distance = np.zeros(number)
        for values, tolerance in conditions:
            difference = np.abs(values[:number] - values[number]) / tolerance
            similar &= difference <= 1
            squared_distance += difference**2

        candidates = np.flatnonzero(similar)
        nearest_first = np.argsort(squared_distance[candidates], kind="stable")
        return np.sort(candidates[nearest_first[: int(self.rules.max_comparables)]])

    def expected_range(self, number: int, comparables: np.ndarray) -> ExpectedRange | None:
        """None while the history is too short to know how wrong the expected value can be."""
        period = self.periods[number]
        baseline = self.baselines[period.basis]
        half_width = baseline.half_width(self.rules.spread_multiplier)
        if half_width is None:
            return None
        half_width = max(half_width, self.rules.min_range_pct / 100)
        if self.composition is None:
            half_width *= self.rules.missing_composition_factor
        expected = baseline.expected(number, comparables)
        if period.basis == "product":
            # An on-spec tonne also carries the steam of the off-spec product. That is no increase in steam.
            expected /= 1 - period.off_spec_share
        return ExpectedRange(expected, expected * (1 - half_width), expected * (1 + half_width))


def _compare_one(number: int, comparables: np.ndarray, history: _History) -> ComparedPeriod:
    period, rules = history.periods[number], history.rules
    if period.cause in EXCLUDING_CAUSES:
        return ComparedPeriod(period, "excluded", period.cause, period.reason)
    if period.cause:
        return ComparedPeriod(period, "insufficient", period.cause, period.reason)
    if history.composition is not None and period.metrics["feed_composition"] is None:
        reason = "No valid laboratory result for feed composition in this period."
        return ComparedPeriod(period, "insufficient", Cause.NO_COMPOSITION, reason)
    if len(comparables) < rules.min_comparables:
        reason = f"Only {len(comparables)} comparable periods. The limit is {rules.min_comparables:g}."
        return ComparedPeriod(period, "insufficient", Cause.FEW_COMPARABLES, reason)
    expected = history.expected_range(number, comparables)
    if expected is None:
        reason = "The history is too short to know the normal spread of specific steam."
        return ComparedPeriod(period, "insufficient", Cause.FEW_COMPARABLES, reason)

    actual = period.metrics["specific_steam"]
    status = "high" if actual > expected.high else "low" if actual < expected.low else "normal"
    if status == "high" and actual * _share_with_closed_balance(period) <= expected.high:
        reason = (
            f"Specific steam looks {(actual / expected.expected - 1) * 100:.1f} % high, but the material "
            f"balance error of {period.metrics['balance_error_pct']:.1f} % can explain it."
        )
        return ComparedPeriod(period, "excluded", Cause.BALANCE, reason)
    return ComparedPeriod(period, status, None, None, expected, tuple(comparables.tolist()))


def _share_with_closed_balance(period: MeasuredPeriod) -> float:
    """What is left of specific steam if the whole balance error is in the flow that steam is divided by.

    Distillate is only a part of the feed, so a small balance error can hide a large distillate meter error.
    """
    feed, distillate = period.metrics["feed_flow"], period.metrics["distillate_flow"]
    missing = period.metrics["balance_error_pct"] / 100 * feed
    if period.basis == "feed":
        return feed / (feed + max(-missing, 0))
    return distillate / (distillate + max(missing, 0))


def _mostly_inside(span: Span, accepted: list[Span]) -> bool:
    """Period limits can move after a rule change, so a review applies to each period it covers by half."""
    overlap = sum(max(0, min(span[1], end) - max(span[0], start)) for start, end in accepted)
    return 2 * overlap >= span[1] - span[0]
