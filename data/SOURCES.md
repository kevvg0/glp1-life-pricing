# Data sources

All pulled 26 December 2026.

## In this folder
**`ssa_period_life_table_2023.csv`**: US Social Security Administration period life table for 2023, used in the 2026
Trustees Report. Original: https://www.ssa.gov/oact/STATS/table4c6.html (US government work, public domain).

ssa.gov refuses scripted downloads, so the numbers did **not** come straight from SSA. `src/build_life_table.py` reads the
death probabilities from a public copy ([sw23/life-model](https://github.com/sw23/life-model), pinned to commit `fafe62f`), then checks them:

| Check | Result |
|---|---|
| Unrelated copy ([whhxf/yourdeathclock-life-tables](https://github.com/whhxf/yourdeathclock-life-tables), commit `fafaf92`): rebuild life expectancy at all 93 ages it holds (18 to 110), both sexes | largest gap 0.005 years, which is rounding |
| Values shown for ssa.gov's page in web search results, ages 45, 55 and 65 | death probabilities identical, life expectancies match to rounding |

Age 119 is set to 1.0 to close the table (SSA prints 0.926604 there). `e_male` and `e_female` are recomputed, not copied.
**To confirm by hand:** open the SSA page in a browser and compare a few rows.

## Published scenarios (typed into `config/assumptions.yaml`)
| Figure | Source | Read at source? |
|---|---|---|
| US mortality cut by 2045: 1.0%, 3.5%, 8.8%; cut by age band (tables 5 to 7) | RGA, [Weighing the evidence](https://www.rgare.com/knowledge-center/article/rga-glp-1-study--weighing-the-evidence), November 2025, page and PDF | Yes |
| US mortality cut by 2045: 2.3%, 4.0%, 6.4% | Swiss Re, [press release](https://www.swissre.com/press-release/GLP-1-drugs-may-reduce-mortality-by-up-to-6-4-in-the-US-by-2045/3f8ec083-2b76-4eea-88cb-e5af644e045d) and [article](https://www.swissre.com/risk-knowledge/living-longer-healthier-lives/future-of-metabolic-health-and-weight-loss-drugs.html), September 2025 | Yes |
| 64.8% of patients without type 2 diabetes and 46.5% with it stop within a year (125,474 adults) | Rodriguez et al., JAMA Network Open, January 2025, [PMC11786232](https://pmc.ncbi.nlm.nih.gov/articles/PMC11786232) | Yes, from the open-access text |

## Insured-life tables (not stored here)
Society of Actuaries 2015 VBT Unismoke (tables 3273, 3274) and 2012 IAM Basic (2581, 2582), read at run time from the
[pymort](https://pypi.org/project/pymort/) package, which bundles the SOA's mort.soa.org tables.
