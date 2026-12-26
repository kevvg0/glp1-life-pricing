"""Reprice everything and write results/ and figures/:  uv run python src/run_pipeline.py"""
from __future__ import annotations

import json
import sys

import matplotlib

matplotlib.use("Agg")
import matplotlib.pyplot as plt
import numpy as np
import pandas as pd

from glp1.engine import PricingEngine, level_from_cumulative
from glp1.model import ROOT, load_config, load_life_table, make_scenario, price

BLUE, ORANGE, TEXT, MUTED, GRID = "#257de0", "#f47230", "#191919", "#666666", "#e6e6e6"
RES, FIG = ROOT / "results", ROOT / "figures"
plt.rcParams.update({"font.family": "DejaVu Sans", "font.size": 10, "text.color": TEXT, "axes.edgecolor": GRID,
                     "axes.labelcolor": MUTED, "xtick.color": MUTED, "ytick.color": TEXT, "savefig.dpi": 200})
PRODUCTS = ["term_premium", "annuity", "annuity_from_65", "life_expectancy"]


def scenario_table(t, cfg) -> pd.DataFrame:
    rows = []
    for sex in ("both", "male", "female"):
        for age in cfg["pricing"]["ages"]:
            base = price(t, cfg, age, sex=sex)
            for by_age in (False, True):
                for s in cfg["scenarios"]:
                    p = price(t, cfg, age, make_scenario(cfg, s["cut"], by_age=by_age), sex=sex)
                    row = {"sex": sex, "age": age, "cut_pattern": "RGA age pattern" if by_age else "same at every age",
                           "scenario": s["name"], "cut_by_2045": s["cut"]}
                    for k in PRODUCTS:
                        row |= {f"{k}_base": base[k], k: p[k], f"{k}_change": p[k] / base[k] - 1}
                    rows.append(row)
    return pd.DataFrame(rows)


def sensitivity_table(t, cfg, cut) -> pd.DataFrame:
    """One input at a time, around the central case. Term at 45 and annuity at 65."""
    a, s, i0 = cfg["adherence"], cfg["sensitivity"], cfg["pricing"]["interest"]
    cases = [("Interest rate", s["interest"], lambda v: (cut, 1.0, v)),
             ("Mortality cut by 2045", s["cut"], lambda v: (v, 1.0, i0)),
             ("Adherence multiplier", [a["low"], a["high"]], lambda v: (cut, v, i0))]
    rows = []
    for product, age in (("term_premium", 45), ("annuity", 65)):
        centre = price(t, cfg, age, make_scenario(cfg, cut))[product]
        for name, values, unpack in cases:
            for v in values:
                c, ad, i = unpack(v)
                p = price(t, cfg, age, make_scenario(cfg, c, ad), i)[product]
                no_drug = price(t, cfg, age, None, i)[product]
                rows.append({"product": product, "age": age, "input": name, "value": v, "price": p,
                             "price_vs_central": p / centre - 1, "drug_effect": p / no_drug - 1})
    return pd.DataFrame(rows)


def alternatives_table(t, cfg, cut) -> pd.DataFrame:
    """Other defensible ways to build the central case. Drug effect on each product."""
    def level(c):
        return make_scenario(cfg, c)

    stay = cfg["adherence"]["one_year_persistence"]
    cases = [("Central: 3.5% by 2045, same at every age", level(cut)),
             ("RGA's age pattern", make_scenario(cfg, cut, by_age=True)),
             ("Cut again for quitters (double-counts)", make_scenario(cfg, cut, stay)),
             ("Swiss Re baseline, read as level in 2045", level(0.040)),
             ("Swiss Re baseline, read as share of all deaths 2025-45", level(level_from_cumulative(0.040)))]
    rows = []
    for name, sc in cases:
        for product, age in (("term_premium", 45), ("annuity", 65)):
            rows.append({"case": name, "level_2045": sc.level_2045 * sc.persistence, "product": product,
                         "change": price(t, cfg, age, sc)[product] / price(t, cfg, age)[product] - 1})
    return pd.DataFrame(rows).pivot(index=["case", "level_2045"], columns="product", values="change").reset_index()


def insured_table(t, cfg, cut) -> pd.DataFrame:
    """Same scenario on insured-life tables from the Society of Actuaries (via pymort)."""
    from pymort import MortXML

    p, sc, rows = cfg["pricing"], make_scenario(cfg, cut), []
    for sex, vbt, iam in (("male", 3273, 2581), ("female", 3274, 2582)):
        m = MortXML.from_id(vbt)
        assert m.ContentClassification.TableName.lower().startswith(f"2015 vbt unismoke {sex}")
        select = m.Tables[0].Values["vals"]
        q = np.zeros(120)  # only policy years 1 to 20 matter, and all fall in the 25-year select period
        q[45:65] = [select[(45, d)] for d in range(1, 21)]
        e = PricingEngine(q, p["interest"], p["issue_year"])
        b, n = (e.net_level_premium(45, 20, p["term_benefit"], x) for x in (None, sc))
        rows.append(("Term, age 45", "2015 VBT (insured lives)", sex, b, n))
        m = MortXML.from_id(iam)
        assert "2012 IAM Basic" in m.ContentClassification.TableName
        assert f"– {sex}" in m.ContentClassification.TableName.lower()
        e = PricingEngine(m.Tables[0].Values["vals"].values, p["interest"], p["issue_year"])
        b, n = (p["annuity_income"] * e.annuity_due(65, None, x) for x in (None, sc))
        rows.append(("Annuity, age 65", "2012 IAM basic (annuity buyers)", sex, b, n))
        for label, k, age in (("Term, age 45", "term_premium", 45), ("Annuity, age 65", "annuity", 65)):
            rows.append((label, "SSA 2023 (general population)", sex, price(t, cfg, age, sex=sex)[k],
                         price(t, cfg, age, sc, sex=sex)[k]))
    d = pd.DataFrame(rows, columns=["product", "table", "sex", "base", "central"])
    d = d.groupby(["product", "table"], as_index=False)[["base", "central"]].mean()
    d["change"] = d["central"] / d["base"] - 1
    return d


def in_force(t, cfg, cut) -> dict:
    """Insurer's gain or loss per policy if prices were set with no drug effect and it then happens."""
    sc, b45 = make_scenario(cfg, cut), price(t, cfg, 45)
    gains = []
    for sex in ("male", "female"):
        e = PricingEngine(t[f"q_{sex}"].values, cfg["pricing"]["interest"], cfg["pricing"]["issue_year"])
        fixed = e.net_level_premium(45, 20, cfg["pricing"]["term_benefit"])
        gains.append(fixed * e.annuity_due(45, 20, sc) - cfg["pricing"]["term_benefit"] * e.term_apv(45, 20, sc))
    loss = price(t, cfg, 65, sc)["annuity"] - price(t, cfg, 65)["annuity"]
    g = float(np.mean(gains))
    return {"term45_gain_per_policy": g, "term45_gain_pct_of_claims": g / b45["term_apv"],
            "annuity65_loss_per_policy": loss, "term_policies_to_offset_one_annuity": loss / g}


def matching_rate_move(t, cfg, cut) -> float:
    """Rise in interest rate that brings the age-65 annuity back to its price with no drug effect."""
    i0, target, sc = cfg["pricing"]["interest"], price(t, cfg, 65)["annuity"], make_scenario(cfg, cut)
    lo, hi = i0, i0 + 0.02
    for _ in range(50):
        mid = (lo + hi) / 2
        lo, hi = (mid, hi) if price(t, cfg, 65, sc, mid)["annuity"] > target else (lo, mid)
    return mid - i0


# ---- charts ------------------------------------------------------------------------------
def clean(ax):
    ax.spines[["top", "right", "left"]].set_visible(False)
    ax.tick_params(length=0)
    ax.set_axisbelow(True)


def chart_scenarios(sc, compact=False):
    d = sc[(sc.sex == "both") & (sc.cut_pattern == "same at every age")]
    term, ann = (d[d.age == a].reset_index(drop=True) for a in (45, 65))
    fig, ax = plt.subplots(figsize=(8, 2.75 if compact else 4))
    y = np.arange(len(term))[::-1]
    for vals, c in ((term.term_premium_change, BLUE), (ann.annuity_change, ORANGE)):
        ax.barh(y, vals * 100, height=0.6, color=c)
        for yy, v in zip(y, vals * 100):
            ax.text(v + (0.08 if v > 0 else -0.08), yy, f"{v:+.1f}%", va="center", ha="left" if v > 0 else "right", fontsize=9)
    ax.axvline(0, color=MUTED, lw=1)
    ax.set_yticks(y, [f"{n} ({c:.1%})" for n, c in zip(term.scenario, term.cut_by_2045)])
    ax.set_xlim(-6.2, 2.6)
    ax.set_xticks([])
    ax.spines["bottom"].set_visible(False)
    clean(ax)
    ax.text(-0.1, len(term) - 0.35, "20-year term premium, age 45", color=BLUE, ha="right", weight="bold", fontsize=9.5)
    ax.text(0.1, len(term) - 0.35, "Life annuity, age 65", color=ORANGE, ha="left", weight="bold", fontsize=9.5)
    ax.set_ylim(-0.6, len(term) + 0.05)
    if not compact:
        fig.suptitle("Term insurance gets cheaper by more than annuities get dearer", x=0.01, ha="left", weight="bold", fontsize=12)
        fig.text(0.01, 0.01, "Scenario label shows the cut in US death rates reached in 2045. Net prices, 5% interest, men and women 50/50.",
                 color=MUTED, fontsize=8)
    fig.tight_layout(rect=(0, 0 if compact else 0.03, 1, 1))
    fig.savefig(FIG / f"price_change_by_scenario{'_compact' if compact else ''}.png")
    plt.close(fig)


def chart_ages(sc):
    d = sc[(sc.sex == "both") & (sc.scenario == "RGA central")]
    fig, axes = plt.subplots(1, 2, figsize=(9, 3.9), sharey=True)
    for ax, k, title in zip(axes, ("term_premium_change", "annuity_change"), ("20-year term premium", "Life annuity starting now")):
        for pattern, c, m in (("same at every age", BLUE, "o"), ("RGA age pattern", ORANGE, "s")):
            g = d[d.cut_pattern == pattern]
            ax.plot(g.age, g[k] * 100, color=c, marker=m, lw=2, ms=6)
        ax.axhline(0, color=MUTED, lw=1)
        ax.grid(axis="y", color=GRID)
        ax.set_xticks(cfg_ages := sorted(d.age.unique()), [f"{a}" for a in cfg_ages])
        ax.set_xlabel("Age when bought")
        ax.set_title(title, loc="left", fontsize=10.5)
        clean(ax)
    axes[0].set_ylabel("Price change, %")
    axes[0].text(38, -1.7, "Same cut at every age", color=BLUE, fontsize=9)
    axes[0].text(38, -3.3, "Cut follows RGA's age pattern", color=ORANGE, fontsize=9)
    axes[0].set_ylim(-3.6, 1)
    fig.suptitle("Central scenario by age: the biggest term discount is at 45", x=0.01, ha="left", weight="bold", fontsize=12)
    fig.tight_layout()
    fig.savefig(FIG / "price_change_by_age.png")
    plt.close(fig)


def chart_tornado(sens):
    fig, axes = plt.subplots(1, 2, figsize=(10, 3.5), sharex=True, sharey=True)
    names = ["Interest rate", "Mortality cut by 2045", "Adherence multiplier"]
    fmt = {"Interest rate": "{:.0%}", "Mortality cut by 2045": "{:.1%}", "Adherence multiplier": "{:.1f}×"}
    for ax, (prod, title) in zip(axes, (("term_premium", "20-year term premium, age 45"), ("annuity", "Life annuity, age 65"))):
        d = sens[sens["product"] == prod]
        for y, n in zip((2, 1, 0), names):
            for (_, r), c in zip(d[d.input == n].iterrows(), (BLUE, ORANGE)):
                v = r.price_vs_central * 100
                ax.barh(y, v, color=c, height=0.5)
                ax.text(v + (0.4 if v > 0 else -0.4), y, f"{fmt[n].format(r.value)}: {v:+.1f}%", va="center",
                        ha="left" if v > 0 else "right", fontsize=8.5)
        ax.axvline(0, color=MUTED, lw=1)
        ax.set_title(title, loc="left", fontsize=10.5)
        ax.set_yticks((2, 1, 0), names)
        ax.set_xticks([])
        ax.spines["bottom"].set_visible(False)
        clean(ax)
    axes[0].set_xlim(-28, 32)
    fig.suptitle("Interest rates move annuity prices far more than the drugs do", x=0.01, ha="left", weight="bold", fontsize=12)
    fig.text(0.01, 0.01, "Change from the central price (3.5% cut, adherence 1.0×, 5% interest), one input at a time. Blue = low value, orange = high value.",
             color=MUTED, fontsize=8)
    fig.tight_layout(rect=(0, 0.04, 1, 1))
    fig.savefig(FIG / "sensitivity_tornado.png")
    plt.close(fig)


def main() -> int:
    RES.mkdir(exist_ok=True), FIG.mkdir(exist_ok=True)
    cfg, t = load_config(), load_life_table()
    cut = next(s["cut"] for s in cfg["scenarios"] if s["name"] == cfg["central"])
    sc, sens = scenario_table(t, cfg), sensitivity_table(t, cfg, cut)
    alt, ins, book = alternatives_table(t, cfg, cut), insured_table(t, cfg, cut), in_force(t, cfg, cut)
    book["annuity65_matching_rate_rise"] = matching_rate_move(t, cfg, cut)
    for name, d in (("price_changes", sc), ("sensitivity", sens), ("alternatives", alt), ("insured_lives", ins)):
        d.to_csv(RES / f"{name}.csv", index=False, float_format="%.6f")
    chart_scenarios(sc), chart_scenarios(sc, True), chart_ages(sc), chart_tornado(sens)

    flat = sc[(sc.sex == "both") & (sc.cut_pattern == "same at every age")].set_index(["scenario", "age"])
    summary = {"by_scenario": [{"scenario": s["name"], "cut": s["cut"],
                                "term45": flat.loc[(s["name"], 45), "term_premium_change"],
                                "annuity65": flat.loc[(s["name"], 65), "annuity_change"]} for s in cfg["scenarios"]],
               "central": {str(a): {k: float(flat.loc[(cfg["central"], a), k]) for k in
                                    [f"{p}{x}" for p in PRODUCTS for x in ("_base", "", "_change")]} for a in cfg["pricing"]["ages"]},
               "in_force": book, "sensitivity": sens.to_dict("records"), "alternatives": alt.to_dict("records"),
               "insured": ins.to_dict("records")}
    (RES / "summary.json").write_text(json.dumps(summary, indent=1))
    pd.set_option("display.width", 200)
    print(sens.round(4).to_string(), alt.round(4).to_string(), ins.round(4).to_string(), json.dumps(book, indent=1), sep="\n\n")
    return 0


if __name__ == "__main__":
    sys.exit(main())
