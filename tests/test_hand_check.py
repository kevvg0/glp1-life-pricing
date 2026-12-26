"""The Python engine must reproduce the spreadsheet, which shares no code with it."""
import openpyxl
import pytest

from glp1.model import ROOT, load_config, load_life_table, make_scenario, price

CFG, TABLE = load_config(), load_life_table()


@pytest.mark.parametrize("sheet,age,key", [("Term_M45", 45, "term_premium"), ("Annuity_M65", 65, "annuity")])
def test_engine_matches_spreadsheet(sheet, age, key):
    ws = openpyxl.load_workbook(ROOT / "tests" / "hand_check.xlsx", data_only=True)[sheet]
    assert price(TABLE, CFG, age, sex="male")[key] == pytest.approx(ws["B14"].value, rel=1e-9)
    assert price(TABLE, CFG, age, make_scenario(CFG, 0.035), sex="male")[key] == pytest.approx(ws["C14"].value, rel=1e-9)


def test_life_table_matches_published_life_expectancy():
    # SSA's own page: life expectancy at 65 is 18.12 (men) and 20.66 (women)
    assert price(TABLE, CFG, 65, sex="male")["life_expectancy"] == pytest.approx(18.12, abs=0.011)
    assert price(TABLE, CFG, 65, sex="female")["life_expectancy"] == pytest.approx(20.66, abs=0.011)


def test_age_pattern_follows_rga_table():
    s = make_scenario(CFG, 0.035, by_age=True)
    for age, cut in [(30, 0.035), (50, 0.051), (65, 0.046), (80, 0.026), (90, 0.018)]:
        assert s.reduction(2045, age) == pytest.approx(cut)


def test_every_scenario_lowers_term_and_raises_annuities():
    for age in CFG["pricing"]["ages"]:
        base = price(TABLE, CFG, age)
        for s in CFG["scenarios"]:
            p = price(TABLE, CFG, age, make_scenario(CFG, s["cut"]))
            assert p["term_premium"] < base["term_premium"] and p["annuity"] > base["annuity"]
