"""Glue between the config, the life table and the pricing engine. Used by the pipeline and the app."""
from __future__ import annotations

from pathlib import Path

import numpy as np
import pandas as pd
import yaml

from .engine import MortalityScenario, PricingEngine

ROOT = Path(__file__).resolve().parents[2]
SEXES = ("male", "female")


def load_config() -> dict:
    return yaml.safe_load((ROOT / "config" / "assumptions.yaml").read_text())


def load_life_table() -> pd.DataFrame:
    return pd.read_csv(ROOT / "data" / "ssa_period_life_table_2023.csv", index_col="age")


def rga_age_factor(cfg: dict, n_ages: int = 120) -> np.ndarray:
    """RGA's central cut by age band, divided by its all-age 3.5%, so 1.0 means 'average'."""
    overall = next(s["cut"] for s in cfg["scenarios"] if s["name"] == cfg["central"])
    f = np.ones(n_ages)
    for b in cfg["rga_central_by_age"]:
        f[b["from"]:b["to"] + 1] = b["cut"] / overall
    return f


def make_scenario(cfg: dict, cut: float, adherence: float = 1.0, by_age: bool = False, name: str = "") -> MortalityScenario:
    r = cfg["ramp"]
    return MortalityScenario(name, cut, adherence, r["start_year"], r["target_year"],
                             rga_age_factor(cfg) if by_age else None)


def price(table: pd.DataFrame, cfg: dict, age: int, scenario: MortalityScenario | None = None,
          interest: float | None = None, sex: str = "both", n: int | None = None) -> dict:
    """Prices for one age. sex='both' averages the male and female prices 50/50."""
    p = cfg["pricing"]
    i = p["interest"] if interest is None else interest
    n = n or p["term_years"]
    out = []
    for s in SEXES if sex == "both" else (sex,):
        e = PricingEngine(table[f"q_{s}"].values, i, p["issue_year"])
        out.append((p["term_benefit"] * e.term_apv(age, n, scenario),
                    e.net_level_premium(age, n, p["term_benefit"], scenario),
                    p["annuity_income"] * e.annuity_due(age, None, scenario),
                    p["annuity_income"] * e.deferred_annuity_due(age, 65, scenario),
                    e.life_expectancy(age, scenario)))
    m = np.mean(out, axis=0)
    return dict(zip(("term_apv", "term_premium", "annuity", "annuity_from_65", "life_expectancy"), map(float, m)))
