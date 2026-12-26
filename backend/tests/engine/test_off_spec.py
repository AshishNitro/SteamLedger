"""Off-spec product: the share in a period, steam per tonne of feed, and the separate warning."""

import pandas as pd
import pytest

from app.engine.pipeline import analyze

FEED_STEAM = 0.44  # 4.4 t/h steam on 10 t/h feed


def make_off_spec(plant, first, last, purity=99.0):
    plant.set_lab("distillate_purity", purity, plant.period_start(first), plant.period_start(last + 1))


def make_first_half_off_spec(plant, number):
    """The first of the two samples in this period is off-spec."""
    start = plant.period_start(number)
    plant.set_lab("distillate_purity", 99.4, start, start + pd.Timedelta("1h"))


def test_the_off_spec_share_is_the_time_until_the_next_sample(quiet_plant):
    plant = quiet_plant(days=2)
    start = plant.period_start(2)
    plant.drop_lab("distillate_purity", start, plant.period_start(3))
    for hour, purity in ((1, 99.7), (3, 99.4), (5, 99.6)):
        plant.add_lab("distillate_purity", start + pd.Timedelta(hours=hour), purity)
    period = analyze(plant.input()).periods[2]
    # The first sample stands for 0 to 3 h, the off-spec one for 3 to 5 h, and the last one for 5 to 8 h.
    assert period.off_spec_share == pytest.approx(2 / 8)
    assert period.metrics["product_t"] == pytest.approx(6 * 4.0, rel=1e-3)
    assert period.metrics["specific_steam"] == pytest.approx(8 * 4.4 / 24, rel=1e-3)
    assert (period.basis, period.purity_sampled_at) == ("product", start + pd.Timedelta("5h"))


def test_the_sample_time_is_shown_without_the_laboratory_lag(quiet_plant):
    plant = quiet_plant(days=2)
    period = analyze(plant.input(lab_lag_minutes=30)).periods[2]
    # The sample at the start of period 3 describes the column 30 min earlier, so it belongs to period 2.
    assert period.purity_sampled_at == plant.period_start(3)


@pytest.mark.parametrize(("steam_factor", "status"), [(1.0, "normal"), (1.024, "normal"), (1.026, "high")])
def test_a_partly_off_spec_period_is_compared_at_the_same_off_spec_share(quiet_plant, steam_factor, status):
    plant = quiet_plant()
    make_first_half_off_spec(plant, 28)
    plant.set_specific_steam(1.1 * steam_factor, 28)
    period = analyze(plant.input()).periods[28]
    assert (period.off_spec_share, period.basis) == (0.5, "product")
    # Half of the product counts, so an on-spec tonne carries twice the steam.
    assert period.metrics["specific_steam"] == pytest.approx(2.2 * steam_factor, rel=1e-3)
    assert period.expected == pytest.approx(2.2, rel=1e-3)
    assert period.expected_high == pytest.approx(2.2 * 1.025, rel=1e-3)
    assert period.status == status


def test_too_little_on_spec_product_gives_no_result(quiet_plant):
    plant = quiet_plant()
    make_first_half_off_spec(plant, 28)
    period = analyze(plant.input({"min_product_t": 20})).periods[28]
    assert (period.status, period.reason) == (
        "insufficient",
        "Only 16.0 t of on-spec product. The limit is 20.0 t.",
    )


def test_off_spec_product_without_high_steam_gives_no_warning(quiet_plant):
    plant = quiet_plant()
    make_off_spec(plant, 28, 31)
    result = analyze(plant.input())
    period = result.periods[28]
    assert (period.status, period.basis, period.off_spec_share) == ("normal", "feed", 1)
    assert period.metrics["product_t"] == 0
    assert period.metrics["specific_steam"] == pytest.approx(FEED_STEAM, rel=1e-3)
    assert period.expected == pytest.approx(FEED_STEAM, rel=1e-3)
    assert result.deviations == ()
    assert result.summary.off_spec_warnings == 0


def test_high_steam_while_off_spec_is_a_separate_warning(quiet_plant):
    plant = quiet_plant()
    make_off_spec(plant, 28, 29)
    plant.scale("steam_flow", 1.10, plant.period_start(28), plant.period_start(30))
    result = analyze(plant.input(steam_cost_per_t=30))
    [warning] = result.deviations
    assert (warning.kind, warning.basis, warning.periods) == ("off_spec_steam", "feed", (28, 29))
    assert (warning.level, warning.off_spec_share) == ("investigate", 1)
    assert warning.purity == pytest.approx(99.0)
    assert warning.purity_limit == 99.5
    assert warning.purity_sampled_at == plant.period_start(29) + pd.Timedelta("4h")
    assert warning.specific_steam == pytest.approx(FEED_STEAM * 1.1, rel=1e-3)
    assert warning.expected == pytest.approx(FEED_STEAM, rel=1e-3)
    # 10 % of 0.44 t/t on 2 periods x 8 h x 10 t/h feed
    assert warning.excess_steam_t == pytest.approx(0.044 * 160, rel=2e-3)
    assert warning.checks[0] == "The product is off-spec. Confirm the result with a new sample."
    assert (result.summary.off_spec_warnings, result.summary.deviations) == (1, 1)
    assert result.summary.excess_steam_t == warning.excess_steam_t


def test_one_off_spec_period_with_high_steam_is_not_yet_a_warning(quiet_plant):
    plant = quiet_plant()
    make_off_spec(plant, 28, 28)
    plant.scale("steam_flow", 1.10, plant.period_start(28), plant.period_start(29))
    result = analyze(plant.input())
    assert result.periods[28].status == "high"
    assert result.deviations == ()


def test_the_two_bases_never_mix(quiet_plant):
    plant = quiet_plant(days=14)
    make_off_spec(plant, 30, 31)
    plant.scale("steam_flow", 1.10, plant.period_start(28), plant.period_start(34))
    make_off_spec(plant, 36, 36)
    make_first_half_off_spec(plant, 37)
    result = analyze(plant.input())
    assert [(d.index, d.kind, d.basis, d.periods) for d in result.deviations] == [
        (0, "high_steam", "product", (28, 29, 32, 33)),
        (1, "off_spec_steam", "feed", (30, 31)),
    ]
    # Only fully on-spec periods with normal steam may be compared with, on either basis.
    never_comparable = {28, 29, 30, 31, 32, 33, 36, 37}
    assert set(result.periods[39].comparables) == set(range(39)) - never_comparable
    assert set(result.periods[36].comparables) == set(range(36)) - never_comparable


def test_a_product_period_with_normal_steam_ends_an_off_spec_warning(quiet_plant):
    plant = quiet_plant()
    make_off_spec(plant, 28, 28)
    make_off_spec(plant, 30, 30)
    for number in (28, 30):
        plant.scale("steam_flow", 1.10, plant.period_start(number), plant.period_start(number + 1))
    assert analyze(plant.input()).deviations == ()


@pytest.mark.parametrize(
    ("exponent", "corrected_exponent"),
    [(0.5, 0.5), (-1, 0), (2, 1)],
    ids=["follows the history", "richer feed cannot need less steam", "at most steam per t light product"],
)
def test_expected_steam_per_feed_follows_feed_composition(quiet_plant, exponent, corrected_exponent):
    plant = quiet_plant()
    for number in range(35):
        composition = 42.0 if number == 30 else 41.0 if number % 2 else 39.0
        span = plant.period_start(number), plant.period_start(number + 1)
        plant.set_lab("feed_composition", composition, *span)
        plant.scale("steam_flow", (composition / 40) ** exponent, *span)
    make_off_spec(plant, 30, 30)
    period = analyze(plant.input()).periods[30]
    corrected = [FEED_STEAM * (z / 40) ** exponent * (42 / z) ** corrected_exponent for z in (39, 41)]
    assert period.expected == pytest.approx(sum(corrected) / 2, rel=2e-3)


@pytest.mark.parametrize(("steam_factor", "status"), [(1.02, "excluded"), (1.04, "high")])
def test_a_feed_meter_that_reads_low_can_explain_high_steam_per_feed(quiet_plant, steam_factor, status):
    plant = quiet_plant()
    make_off_spec(plant, 28, 28)
    span = plant.period_start(28), plant.period_start(29)
    # Feed reads 2 % less than distillate plus bottoms. Steam per t feed looks 4.1 % or 6.1 % high.
    plant.scale("feed_flow", 0.98, *span)
    plant.scale("steam_flow", steam_factor, *span)
    assert analyze(plant.input()).periods[28].status == status


def test_off_spec_time_with_a_result_is_usable_and_has_its_own_share(quiet_plant):
    plant = quiet_plant()
    make_off_spec(plant, 2, 2)
    make_off_spec(plant, 28, 29)
    shares = {s.id: (s.hours, s.usable) for s in analyze(plant.input()).summary.time_shares}
    assert shares["off_spec"] == (16, True)
    # Without period 2, the first error comes from period 9, so periods 0 to 27 have too little history.
    assert shares["few_comparables"] == (28 * 8, False)


def test_off_spec_periods_do_not_count_in_the_baseline_error(quiet_plant):
    plant = quiet_plant()
    make_off_spec(plant, 28, 28)
    plant.scale("steam_flow", 1.5, plant.period_start(28), plant.period_start(29))
    assert analyze(plant.input()).summary.range_coverage == 1
