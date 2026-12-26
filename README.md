# What do weight-loss drugs do to life insurance prices?

**Question.** If GLP-1 drugs such as Ozempic and Wegovy lower US death rates, how much cheaper does term life insurance
get, and how much more expensive do annuities get?

**Answer.** With RGA's central estimate (death rates 3.5% lower by 2045), **a 20-year term premium falls 2.1% at age 45
and a life annuity costs 0.5% more at age 65**. Across six published scenarios, term falls 0.6% to 5.3% and annuities
rise 0.2% to 1.4%. The one-page write-up is [report.pdf](report.pdf).

![Price change by scenario](figures/price_change_by_scenario.png)

| Age | Term premium | with drugs | change | Annuity price | with drugs | change |
|---|---|---|---|---|---|---|
| 35 | $1,392 | $1,364 | −2.0% | $180,429 | $180,861 | +0.2% |
| 45 | $2,699 | $2,643 | −2.1% | $166,827 | $167,378 | +0.3% |
| 55 | $5,679 | $5,564 | −2.0% | $147,421 | $148,066 | +0.4% |
| 65 | $12,558 | $12,321 | −1.9% | $122,490 | $123,153 | +0.5% |

Central scenario. $500,000 of 20-year term cover, yearly premium; $10,000 a year for life starting now. Before expenses
and profit, 5% interest, men and women 50/50. All scenarios, ages and sexes are in `results/price_changes.csv`.

## Method
1. **Life table:** SSA 2023 period table, cross-checked against a second copy (`data/SOURCES.md`).
2. **Engine** (`src/glp1/engine.py`): death probabilities → survival → present values, vectorized in numpy.
   Net level premium P = A¹<sub>x:20</sub> / ä<sub>x:20</sub>.
3. **Scenario:** the cut in death rates rises in a straight line from 0 in 2025 to its target in 2045, then holds.
4. **Reprice** both products at 35, 45, 55 and 65, then vary one input at a time.

## What else came out
- **The term discount is smaller than the mortality cut** because the benefit phases in while the policy runs.
- **Interest rates matter far more for annuities.** A 0.07 point rise in rates cancels the whole central increase.
- **The two products hedge each other.** If prices ignored the drugs, the insurer gains about $710 on one $500,000 term policy
  sold at 45 and loses about $660 on one $10,000 annuity sold at 65.
- **Annuities that start later are hit harder:** bought at 45 to start at 65, the price rises 1.2%.

![Sensitivities](figures/sensitivity_tornado.png)

## Judgment calls
- **Adherence is a multiplier on the published cut (1.0 = as published).** Both reinsurers already allow for people quitting, so
  cutting again by the one-third who stay a full year would double-count. That stricter version gives −0.7% for term and +0.2% for annuities.
- **"By 2045" is read as the level reached in 2045.** RGA's yearly figures (0.18% a year for 20 years) confirm this for RGA.
  Swiss Re's "cumulative" is ambiguous; read as a share of all deaths over 20 years, its 4.0% baseline gives −4.6% for term, not −2.4%.
- **The headline uses the same cut at every age**, for simplicity. RGA's own age pattern gives −2.9% for term at 45 and +0.4% for annuities at 65.
- **5% interest, 2027 issue and the 0.5 to 1.5 adherence range** are my choices. All inputs are in `config/assumptions.yaml`.

## Limitations
- The scenarios are for the general population. Insured people are healthier, and RGA expects a smaller effect for them. On
  insured-life tables the same cut gives similar percentages (−2.4% term, +0.5% annuity), but the cut itself is probably smaller.
- Long-term adherence is unknown.
- Death rates are otherwise frozen at 2023 levels, with no other mortality improvement. Real annuity prices include some.
- Net prices only: no expenses, profit, lapses or underwriting.

## Run it
```bash
uv sync
uv run pytest                          # tests, including a match to tests/hand_check.xlsx
uv run python src/run_pipeline.py      # results/ and figures/
uv run streamlit run app.py            # sliders for every input
```
`src/build_life_table.py` rebuilds the data file, `src/build_hand_check.py` the workbook (needs LibreOffice) and
`src/build_report.py` the PDF (needs Node with Playwright).

`tests/hand_check.xlsx` works out one term policy and one annuity in plain spreadsheet formulas that share no code with the engine.
