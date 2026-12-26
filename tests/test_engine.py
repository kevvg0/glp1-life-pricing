import numpy as np
import pytest

from glp1.engine import MortalityScenario, PricingEngine, level_from_cumulative


@pytest.fixture
def flat():
    """Constant 1% death rate at every age, so everything has a closed form."""
    return PricingEngine(np.full(400, 0.01), interest=0.05)


def test_three_year_term_worked_by_hand():
    # q = 0.1, 0.2, 0.3 and i = 10%:
    # A = 0.1/1.1 + 0.9*0.2/1.21 + 0.72*0.3/1.331 = 0.401953
    # a = 1 + 0.9/1.1 + 0.72/1.21 = 2.413223 ; P = 0.166563
    e = PricingEngine([0.1, 0.2, 0.3, 1.0], interest=0.10)
    assert e.survival(0).tolist() == pytest.approx([1, 0.9, 0.72, 0.504])
    assert e.term_apv(0, 3) == pytest.approx(0.401953, abs=1e-6)
    assert e.annuity_due(0, 3) == pytest.approx(2.413223, abs=1e-6)
    assert e.net_level_premium(0, 3) == pytest.approx(0.166563, abs=1e-6)


def test_constant_mortality_closed_forms(flat):
    vp = 0.99 / 1.05
    assert flat.annuity_due(40, 20) == pytest.approx((1 - vp ** 20) / (1 - vp))
    assert flat.net_level_premium(40, 20) == pytest.approx(0.01 / 1.05)  # P = vq


def test_whole_life_identity(flat):
    # A_x = 1 - d * a-due_x
    whole = flat.term_apv(30, 1000)
    assert whole == pytest.approx(1 - (0.05 / 1.05) * flat.annuity_due(30))


def test_zero_interest_annuity_is_life_expectancy(flat):
    e = PricingEngine(flat.q, interest=0.0)
    assert e.annuity_due(30) == pytest.approx(e.life_expectancy(30) + 0.5)


def test_deferred_annuity_is_endowment_times_later_annuity(flat):
    e_20 = flat.v ** 20 * flat.survival(45)[20]
    assert flat.deferred_annuity_due(45, 65) == pytest.approx(e_20 * flat.annuity_due(65))
    assert flat.deferred_annuity_due(65, 65) == pytest.approx(flat.annuity_due(65))


def test_ramp():
    s = MortalityScenario("x", 0.04)
    assert s.ramp([2020, 2025, 2035, 2045, 2060]).tolist() == [0, 0, 0.5, 1, 1]
    assert s.reduction(2035, 50) == pytest.approx(0.02)
    assert MortalityScenario("x", 0.04, persistence=0.5).reduction(2060, 50) == pytest.approx(0.02)


def test_scenario_moves_prices_the_right_way(flat):
    s = MortalityScenario("x", 0.05)
    assert flat.net_level_premium(45, 20, scenario=s) < flat.net_level_premium(45, 20)
    assert flat.annuity_due(65, scenario=s) > flat.annuity_due(65)


def test_zero_scenarios_change_nothing(flat):
    for s in [MortalityScenario("x", 0.0), MortalityScenario("x", 0.05, persistence=0.0)]:
        assert flat.net_level_premium(45, scenario=s) == flat.net_level_premium(45)


def test_age_factor_tilts_the_cut():
    f = np.linspace(2, 0, 121)
    s = MortalityScenario("x", 0.05, age_factor=f)
    assert s.reduction(2050, 0) == pytest.approx(0.10) and s.reduction(2050, 120) == 0


def test_level_from_cumulative_round_trip():
    level = level_from_cumulative(0.04)
    ramp = np.arange(1, 21) / 20
    assert (level * ramp).mean() == pytest.approx(0.04)
    assert level == pytest.approx(0.07619, abs=1e-5)


def test_bad_inputs(flat):
    with pytest.raises(ValueError):
        PricingEngine([0.1, 1.2], 0.05)
    with pytest.raises(ValueError):
        flat.q_path(500)
