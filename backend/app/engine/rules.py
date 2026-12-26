"""Every limit the analysis uses. A run stores the rule version, so a result can be repeated.

The defaults are engineering starting points. No engineer has approved them for a real column.
To add a rule, add one field here. The API and the Method screen read the list from this model.
"""

from typing import Any, Self

from pydantic import BaseModel, ConfigDict, Field, model_validator


def _rule(
    default: float, low: float, high: float, step: float, group: str, label: str, unit: str, help: str
) -> Any:
    return Field(
        default=default,
        ge=low,
        le=high,
        title=label,
        description=help,
        json_schema_extra={"group": group, "unit": unit, "step": step},
    )


class RuleSet(BaseModel):
    model_config = ConfigDict(extra="forbid", frozen=True)

    gap_minutes: float = _rule(
        15, 1, 1440, 1, "Data quality", "Gap", "min", "Flag missing values that last at least this long."
    )
    stuck_minutes: float = _rule(
        180,
        10,
        2880,
        10,
        "Data quality",
        "Stuck sensor",
        "min",
        "Flag a sensor that repeats exactly the same value for this long.",
    )
    min_good_share: float = _rule(
        0.9,
        0.5,
        1,
        0.01,
        "Data quality",
        "Good data in a period",
        "share",
        "Reject a period with a smaller share of good readings in any required tag.",
    )
    max_balance_error_pct: float = _rule(
        3,
        0.1,
        25,
        0.1,
        "Data quality",
        "Material balance error",
        "%",
        "Reject a period when feed differs from distillate plus bottoms by more.",
    )
    lab_validity_hours: float = _rule(
        8,
        0,
        168,
        0.5,
        "Data quality",
        "Laboratory result valid",
        "h",
        "Without its own sample, a period uses the last earlier result for at most this long.",
    )

    window_minutes: float = _rule(
        120,
        15,
        720,
        5,
        "Stable periods",
        "Stability window",
        "min",
        "Look at changes inside a moving window of this length.",
    )
    max_feed_change_pct: float = _rule(
        5, 0.1, 50, 0.1, "Stable periods", "Feed flow change", "%", "Largest change inside the window."
    )
    max_pressure_change_pct: float = _rule(
        5, 0.1, 50, 0.1, "Stable periods", "Column pressure change", "%", "Largest change inside the window."
    )
    max_top_temperature_change: float = _rule(
        1.5,
        0.1,
        50,
        0.1,
        "Stable periods",
        "Top temperature change",
        "degC",
        "Largest change inside the window.",
    )
    settle_minutes: float = _rule(
        60,
        0,
        1440,
        5,
        "Stable periods",
        "Settling time",
        "min",
        "Skip this much time after an unstable or excluded section.",
    )
    min_period_hours: float = _rule(
        4, 0.5, 48, 0.5, "Stable periods", "Shortest period", "h", "Ignore stable sections that are shorter."
    )
    max_period_hours: float = _rule(
        8,
        1,
        72,
        0.5,
        "Stable periods",
        "Longest period",
        "h",
        "Cut longer stable sections into periods of this length.",
    )

    min_product_t: float = _rule(
        1,
        0,
        10000,
        0.1,
        "Comparison",
        "Smallest on-spec product",
        "t",
        "Do not calculate specific steam below this product mass.",
    )
    feed_tolerance_pct: float = _rule(
        10,
        0.5,
        100,
        0.5,
        "Comparison",
        "Similar feed flow",
        "%",
        "A comparable period is within this difference.",
    )
    pressure_tolerance_pct: float = _rule(
        5,
        0.1,
        100,
        0.1,
        "Comparison",
        "Similar column pressure",
        "%",
        "A comparable period is within this difference.",
    )
    composition_tolerance: float = _rule(
        4,
        0.1,
        100,
        0.1,
        "Comparison",
        "Similar feed composition",
        "wt%",
        "A comparable period is within this difference.",
    )
    min_comparables: float = _rule(
        8,
        3,
        100,
        1,
        "Comparison",
        "Fewest comparable periods",
        "periods",
        "Give no result when there are fewer.",
    )
    max_comparables: float = _rule(
        60, 5, 1000, 1, "Comparison", "Most comparable periods", "periods", "Use only the nearest matches."
    )

    spread_multiplier: float = _rule(
        2.5,
        0.5,
        10,
        0.1,
        "Expected range",
        "Range width",
        "x spread",
        "Half width of the range, as a multiple of the robust spread. A short history makes it wider.",
    )
    min_range_pct: float = _rule(
        2.5,
        0,
        50,
        0.1,
        "Expected range",
        "Smallest half width",
        "%",
        "Measurement error makes a narrower range unrealistic.",
    )
    missing_composition_factor: float = _rule(
        1.3,
        1,
        5,
        0.1,
        "Expected range",
        "No feed composition",
        "x width",
        "Widen the range when feed composition is not measured.",
    )

    min_high_periods: float = _rule(
        2, 1, 20, 1, "Deviations", "High periods in a row", "periods", "One high period alone is often noise."
    )
    merge_gap_hours: float = _rule(
        24,
        0,
        240,
        1,
        "Deviations",
        "Join nearby high periods",
        "h",
        "Join high periods when nothing normal lies between them.",
    )
    watch_increase_pct: float = _rule(
        3, 0, 100, 0.1, "Deviations", "Watch", "%", "A smaller increase stays in the trend without an alert."
    )
    investigate_increase_pct: float = _rule(
        5,
        0,
        100,
        0.1,
        "Deviations",
        "Investigate",
        "%",
        "A smaller increase is only watched, unless other measurements support it.",
    )

    @model_validator(mode="after")
    def _limits_fit_together(self) -> Self:
        if self.min_period_hours > self.max_period_hours:
            raise ValueError("The shortest period must not be larger than the longest period.")
        if self.min_comparables > self.max_comparables:
            raise ValueError(
                "The fewest comparable periods must not be larger than the most comparable periods."
            )
        if self.watch_increase_pct > self.investigate_increase_pct:
            raise ValueError("The watch limit must not be larger than the investigate limit.")
        return self
