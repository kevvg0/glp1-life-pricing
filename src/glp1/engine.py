"""Net pricing engine: survival probabilities, present values and net level premiums.

Conventions
  * q[x] is the probability that a life aged exactly x dies within a year.
  * Death benefits are paid at the end of the year of death.
  * Premiums and annuity payments are made at the start of each year (annuity-due).
  * Everything is net: no expenses, commissions, lapses, tax or profit.
"""
from __future__ import annotations

from dataclasses import dataclass, field

import numpy as np


@dataclass(frozen=True)
class MortalityScenario:
    """A percentage cut in death rates that ramps in linearly, then holds.

    level_2045   cut in annual death rates reached in `target_year` (0.035 = 3.5%)
    persistence  multiplier on that cut. 1.0 takes the published scenario as it stands. The
                 published scenarios already allow for people stopping the drug, so values below
                 1.0 mean "fewer people stay on than the reinsurer assumed".
    age_factor   optional array by age that tilts the cut (1.0 = same at every age)
    """

    name: str = "Baseline"
    level_2045: float = 0.0
    persistence: float = 1.0
    start_year: int = 2025
    target_year: int = 2045
    age_factor: np.ndarray | None = field(default=None, compare=False)

    def ramp(self, year) -> np.ndarray:
        """0 in start_year, rising linearly to 1 in target_year, then flat."""
        t = (np.asarray(year, dtype=float) - self.start_year) / (self.target_year - self.start_year)
        return np.clip(t, 0.0, 1.0)

    def reduction(self, year, age) -> np.ndarray:
        """Fractional cut in q for a life aged `age` in calendar `year`."""
        r = self.level_2045 * self.persistence * self.ramp(year)
        if self.age_factor is not None:
            r = r * self.age_factor[np.asarray(age, dtype=int)]
        return np.clip(r, 0.0, 1.0)


def level_from_cumulative(cumulative: float, n_years: int = 20) -> float:
    """Convert a cut in deaths over the whole period to the level reached at the end.

    With a linear ramp 1/n, 2/n, ..., 1 and a steady number of deaths a year, the average
    cut is (n + 1) / 2n of the final level. So level = cumulative x 2n / (n + 1).
    """
    return cumulative * 2 * n_years / (n_years + 1)


class PricingEngine:
    """Prices a life table: `q` holds annual death probabilities for ages 0, 1, 2, ..."""

    def __init__(self, q, interest: float, issue_year: int = 2027):
        q = np.array(q, dtype=float)
        if q.ndim != 1 or np.any(q < 0) or np.any(q > 1):
            raise ValueError("q must be a 1-D array of probabilities")
        if interest <= -1:
            raise ValueError("interest must be above -100%")
        q[-1] = 1.0  # nobody survives the last age in the table
        self.q, self.i, self.issue_year = q, float(interest), issue_year
        self.v = 1.0 / (1.0 + self.i)

    # ---- survival ------------------------------------------------------------------
    def q_path(self, x: int, scenario: MortalityScenario | None = None) -> np.ndarray:
        """Death probabilities for policy years 0, 1, ... for a life aged x at issue."""
        if not 0 <= x < len(self.q):
            raise ValueError(f"age {x} is outside the table")
        path = self.q[x:].copy()
        if scenario is not None:
            k = np.arange(len(path))
            path = path * (1 - scenario.reduction(self.issue_year + k, x + k))
            path[-1] = 1.0
        return path

    def survival(self, x: int, scenario: MortalityScenario | None = None) -> np.ndarray:
        """k_p_x: probability of being alive at the start of policy year k (first entry is 1)."""
        p = 1 - self.q_path(x, scenario)
        return np.concatenate([[1.0], np.cumprod(p)[:-1]])

    def life_expectancy(self, x: int, scenario: MortalityScenario | None = None) -> float:
        """Complete expectation of life, assuming deaths fall mid-year on average."""
        return float(self.survival(x, scenario)[1:].sum() + 0.5)

    # ---- present values ------------------------------------------------------------
    def term_apv(self, x: int, n: int = 20, scenario: MortalityScenario | None = None) -> float:
        """A^1_{x:n}: present value of 1 paid at the end of the year of death within n years."""
        q, s = self.q_path(x, scenario)[:n], self.survival(x, scenario)[:n]
        return float(np.sum(self.v ** np.arange(1, len(q) + 1) * s * q))

    def annuity_due(self, x: int, n: int | None = None, scenario: MortalityScenario | None = None) -> float:
        """Present value of 1 a year paid in advance while alive, for n years (None = for life)."""
        s = self.survival(x, scenario)[:n]
        return float(np.sum(self.v ** np.arange(len(s)) * s))

    def deferred_annuity_due(self, x: int, start_age: int = 65, scenario: MortalityScenario | None = None) -> float:
        """Present value at age x of 1 a year for life starting at `start_age` if then alive."""
        return self.annuity_due(x, None, scenario) - (
            self.annuity_due(x, start_age - x, scenario) if start_age > x else 0.0)

    # ---- premiums ------------------------------------------------------------------
    def net_level_premium(self, x: int, n: int = 20, benefit: float = 1.0,
                          scenario: MortalityScenario | None = None) -> float:
        """P = benefit x A^1_{x:n} / a-due_{x:n}, paid yearly in advance while alive."""
        return benefit * self.term_apv(x, n, scenario) / self.annuity_due(x, n, scenario)
