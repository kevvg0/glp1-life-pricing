"""Build data/ssa_period_life_table_2023.csv and cross-check it:  uv run python src/build_life_table.py

ssa.gov refuses scripted downloads, so the death probabilities come from a public copy on GitHub.
They are checked against (1) a second, unrelated copy that holds life expectancies, by rebuilding
every life expectancy from the death probabilities, and (2) values shown on ssa.gov itself.
Both copies are pinned to a commit so the result cannot change underneath us.
"""
from __future__ import annotations

import re
import sys
import urllib.request
from io import StringIO
from pathlib import Path

import numpy as np
import pandas as pd

ROOT = Path(__file__).resolve().parents[1]
RAW = "https://raw.githubusercontent.com"
Q_URL = f"{RAW}/sw23/life-model/fafe62fbd52c643eb90898ef0cac9cd3eee8706a/src/life_model/countries/us/mortality.py"
E_URL = f"{RAW}/whhxf/yourdeathclock-life-tables/fafaf9213b4a5c5074f83e69d23fa4a7cf883a95/data/ssa-period-life-table-2023.csv"
# (age, male q, female q, male e, female e) as shown on ssa.gov/oact/STATS/table4c6.html
SSA_PAGE = [(45, 0.003931, 0.002187, 34.21, 38.01), (55, 0.007491, 0.004532, 25.73, 29.01),
            (65, 0.016455, 0.010188, 18.12, 20.66)]


def fetch(url: str) -> str:
    with urllib.request.urlopen(url, timeout=60) as r:
        return r.read().decode()


def expectancy(q: np.ndarray) -> np.ndarray:
    """Complete period life expectancy at every age (deaths fall mid-year on average)."""
    e = np.zeros(len(q) + 1)
    for x in range(len(q) - 1, -1, -1):
        e[x] = 0.5 * q[x] + (1 - q[x]) * (1 + e[x + 1])
    return e[:-1]


def main() -> int:
    rows = re.findall(r"^\s*\[(\d+), ([\d.]+), ([\d.]+)\],", fetch(Q_URL), re.M)
    t = pd.DataFrame(rows, columns=["age", "q_male", "q_female"]).astype({"age": int, "q_male": float, "q_female": float})
    assert t["age"].tolist() == list(range(120)), "expected ages 0 to 119 with no gaps"
    t["e_male"], t["e_female"] = expectancy(t["q_male"].values), expectancy(t["q_female"].values)

    other = pd.read_csv(StringIO(fetch(E_URL))).merge(t, on="age")
    gap = np.maximum((other["male_remaining_years"] - other["e_male"]).abs(),
                     (other["female_remaining_years"] - other["e_female"]).abs())
    print(f"second copy: {len(other)} ages ({other.age.min()} to {other.age.max()}), largest gap {gap.max():.4f} years "
          f"at age {other.age[gap.idxmax()]}")
    for age, qm, qf, em, ef in SSA_PAGE:
        r = t.loc[age]
        assert (r.q_male, r.q_female) == (qm, qf), f"age {age} q differs from ssa.gov"
        assert abs(r.e_male - em) < 0.0151 and abs(r.e_female - ef) < 0.0151, f"age {age} e differs from ssa.gov"
        print(f"ssa.gov page, age {age}: death probabilities and life expectancies match")
    assert gap.max() < 0.0151, "copies disagree"
    t.round({"e_male": 4, "e_female": 4}).to_csv(ROOT / "data" / "ssa_period_life_table_2023.csv", index=False)
    print("wrote data/ssa_period_life_table_2023.csv")
    return 0


if __name__ == "__main__":
    sys.exit(main())
