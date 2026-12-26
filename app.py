"""Interactive version of the pricing model:  uv run streamlit run app.py"""
import sys
from pathlib import Path

import pandas as pd
import streamlit as st

sys.path.insert(0, str(Path(__file__).resolve().parent / "src"))
from glp1.model import load_config, load_life_table, make_scenario, price  # noqa: E402

cfg, table = load_config(), load_life_table()
st.set_page_config(page_title="GLP-1 life pricing", layout="wide")
st.title("What do weight-loss drugs do to life insurance prices?")
st.caption("Net prices from the SSA 2023 US life table. No expenses, profit, lapses or underwriting, so these are not quotes.")

with st.sidebar:
    st.header("Inputs")
    age = st.slider("Age when bought", 25, 80, 45)
    sex = st.radio("Life table", ["both", "female", "male"], format_func={"both": "50/50 blend", "female": "Women", "male": "Men"}.get, horizontal=True)
    cut = st.slider("Cut in death rates by 2045, %", 0.0, 10.0, 3.5, 0.1,
                    help="Published range: 1.0% (RGA pessimistic) to 8.8% (RGA optimistic)") / 100
    adherence = st.slider("Adherence multiplier", 0.0, 2.0, 1.0, 0.05,
                          help="1.0 = as many people stay on the drug as the reinsurer assumed. The published cuts already allow for people who quit.")
    interest = st.slider("Interest rate, %", 1.0, 8.0, 5.0, 0.25) / 100
    by_age = st.toggle("Use RGA's age pattern", help="Larger cut at 45 to 74, smaller at 75 and over")
    cfg["pricing"]["term_benefit"] = st.number_input("Term benefit, $", 50_000, 5_000_000, 500_000, 50_000)
    cfg["pricing"]["annuity_income"] = st.number_input("Annuity income a year, $", 1_000, 200_000, 10_000, 1_000)

base = price(table, cfg, age, None, interest, sex)
new = price(table, cfg, age, make_scenario(cfg, cut, adherence, by_age), interest, sex)

items = [("term_premium", "20-year term, yearly premium", "inverse"), ("annuity", "Life annuity starting now, price", "off")]
if age < 65:
    items.append(("annuity_from_65", "Life annuity starting at 65, price", "off"))
for col, (k, label, color) in zip(st.columns(len(items)), items):
    col.metric(label, f"${new[k]:,.0f}", f"{new[k] / base[k] - 1:+.2%} vs no drug effect", delta_color=color)

st.subheader("Price change as the cut in death rates grows")
steps = [i / 200 for i in range(21)]
curve = [price(table, cfg, age, make_scenario(cfg, c, adherence, by_age), interest, sex) for c in steps]
st.line_chart(pd.DataFrame({"20-year term premium": [(p["term_premium"] / base["term_premium"] - 1) * 100 for p in curve],
                            "Life annuity starting now": [(p["annuity"] / base["annuity"] - 1) * 100 for p in curve]},
                           index=pd.Index([c * 100 for c in steps], name="Cut in death rates by 2045, %")),
              color=["#257de0", "#f47230"], x_label="Cut in death rates by 2045, %", y_label="Price change, %")

st.subheader("Published scenarios with these inputs")
rows = []
for s in cfg["scenarios"]:
    p = price(table, cfg, age, make_scenario(cfg, s["cut"], adherence, by_age), interest, sex)
    rows.append({"Scenario": s["name"], "Cut by 2045": f"{s['cut']:.1%}", "Term premium": f"${p['term_premium']:,.0f}",
                 "Term change": f"{p['term_premium'] / base['term_premium'] - 1:+.2%}", "Annuity price": f"${p['annuity']:,.0f}",
                 "Annuity change": f"{p['annuity'] / base['annuity'] - 1:+.2%}"})
st.dataframe(pd.DataFrame(rows), hide_index=True, width="stretch")
