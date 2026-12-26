"""Build the one-page report from results/summary.json:  uv run python src/build_report.py

Writes results/report.html, then prints it to report.pdf with headless Chromium (Playwright for Node).
"""
from __future__ import annotations

import base64
import json
import subprocess
import sys

from glp1.model import ROOT


def main() -> int:
    s = json.loads((ROOT / "results" / "summary.json").read_text())
    c, book = s["central"], s["in_force"]
    lo, hi = s["by_scenario"][0], s["by_scenario"][-1]
    alt = {r["case"]: r for r in s["alternatives"]}
    age_pattern = alt["RGA's age pattern"]
    deaths = alt["Swiss Re baseline, read as share of all deaths 2025-45"]
    ins = {r["table"]: r for r in s["insured"]}
    vbt = ins["2015 VBT (insured lives)"]
    sens = {(r["product"], r["input"], r["value"]): r["price_vs_central"] for r in s["sensitivity"]}
    t45, a65 = c["45"], c["65"]
    img = base64.b64encode((ROOT / "figures" / "price_change_by_scenario_compact.png").read_bytes()).decode()

    def p(x, d=1):
        return f"{abs(x):.{d}%}"

    rows = "".join(
        f"<tr><td>{a}</td><td>${v['term_premium_base']:,.0f}</td><td>${v['term_premium']:,.0f}</td><td>&minus;{p(v['term_premium_change'])}</td>"
        f"<td>${v['annuity_base']:,.0f}</td><td>${v['annuity']:,.0f}</td><td>+{p(v['annuity_change'])}</td></tr>" for a, v in c.items())
    html = f"""<!DOCTYPE html><html><head><meta charset="utf-8"><title>Weight-loss drugs and life insurance prices</title>
<style>
@page {{ size: Letter; margin: 0.42in 0.6in; }}
body {{ font-family: "Helvetica Neue", Arial, sans-serif; color: #191919; font-size: 9.2pt; line-height: 1.28; }}
h1 {{ font-size: 17pt; margin: 0 0 2px; }}
.sub {{ color: #666; font-size: 9pt; margin-bottom: 10px; }}
h2 {{ font-size: 10.5pt; text-transform: uppercase; letter-spacing: .04em; color: #257de0; margin: 8px 0 2px; }}
p {{ margin: 0 0 5px; }} ul {{ margin: 2px 0 0 0; padding-left: 16px; }} li {{ margin-bottom: 2px; }}
.big {{ font-size: 12pt; }}
img {{ width: 66%; display: block; margin: 2px auto 0; }}
.cap {{ color: #666; font-size: 7.8pt; text-align: center; margin-bottom: 4px; }}
table {{ border-collapse: collapse; margin: 4px auto 6px; font-size: 8.8pt; }}
th, td {{ padding: 1.5px 10px; text-align: right; border-bottom: 1px solid #e6e6e6; }} th {{ color: #666; font-weight: normal; }}
</style></head><body>
<h1>What do weight-loss drugs do to life insurance prices?</h1>
<div class="sub">Actuarial portfolio project · Data: Social Security 2023 life table; RGA and Swiss Re 2025 mortality scenarios</div>

<h2>The question</h2>
<p>If drugs like Ozempic and Wegovy help Americans live longer, how much cheaper does life insurance get, and how much
more does a guaranteed income for life cost?</p>

<h2>The method</h2>
<p>I built a pricing model that follows people of each age year by year and adds up what an insurer expects to pay, in
today's money at 5% interest. I then lowered death rates step by step to the level that two large reinsurers expect by 2045
(RGA's central estimate is 3.5%) and priced everything again. The model matches a separate spreadsheet that works out
the same prices one step at a time.</p>

<h2>The finding</h2>
<p class="big"><b>A 3.5% cut in death rates makes 20-year term insurance {p(t45['term_premium_change'])} cheaper at age 45 and a
lifetime annuity {p(a65['annuity_change'])} dearer at age 65.</b></p>
<img src="data:image/png;base64,{img}">
<div class="cap">Price change by published scenario. The number in brackets is the cut in US death rates reached in 2045.</div>
<table><tr><th>Age</th><th>Term premium</th><th>with drugs</th><th>change</th><th>Annuity price</th><th>with drugs</th><th>change</th></tr>{rows}</table>
<div class="cap">Central scenario. $500,000 of 20-year term cover (yearly premium); $10,000 a year for life, starting now. Men and women 50/50, before expenses and profit.</div>
<ul>
<li><b>Who gains:</b> term buyers, and insurers with term policies already sold: about ${book['term45_gain_per_policy']:,.0f} in today's
money per policy sold at 45 at today's price. <b>Who loses:</b> annuity sellers, about ${book['annuity65_loss_per_policy']:,.0f} per annuity sold at 65.
At these sizes one policy roughly offsets the other, so a company selling both is partly protected.</li>
<li><b>Why less than 3.5%:</b> the benefit builds up over 20 years, so a 20-year policy sold in 2027 runs mostly before the full effect.</li>
<li><b>Interest rates matter more.</b> A rise of just {book['annuity65_matching_rate_rise'] * 100:.2f} percentage points
cancels the annuity increase. Moving from 5% to 3% raises the annuity price {p(sens[('annuity', 'Interest rate', 0.03)], 0)}.</li>
<li><b>Range:</b> term falls {p(lo['term45'])} to {p(hi['term45'])} and annuities rise {p(lo['annuity65'])} to {p(hi['annuity65'])}
across the published scenarios. Using RGA's larger cut for ages 45 to 74, the term discount is {p(age_pattern['term_premium'])}.</li>
</ul>

<h2>What this cannot tell you</h2>
<ul>
<li>The scenarios describe all Americans. People who buy insurance are healthier, and RGA expects a smaller effect for them. On an
insured-lives table the same cut gives a similar percentage ({p(vbt['change'])}), but the real cut is probably smaller.</li>
<li>Nobody knows how many people will stay on the drugs for decades. About two-thirds of patients without diabetes stop within a year;
the published scenarios already try to allow for this.</li>
<li>Swiss Re's "cumulative" cut can be read two ways. If it means 4% of all deaths over 20 years, term falls {p(deaths['term_premium'])}, not
{p(s['by_scenario'][3]['term45'])}.</li>
<li>These are not quotes: no expenses, profit, cancellations or other improvements in life expectancy are included.</li>
</ul>
</body></html>"""
    out = ROOT / "results" / "report.html"
    out.write_text(html)
    js = ("const {chromium}=require('playwright');(async()=>{const b=await chromium.launch();"
          "const p=await b.newPage();await p.goto('file://'+process.argv[1]);"
          "await p.pdf({path:process.argv[2],format:'Letter',printBackground:true,preferCSSPageSize:true});"
          "await b.close();})();")
    subprocess.run(["node", "-e", js, str(out), str(ROOT / "report.pdf")], check=True)
    print("wrote report.pdf")
    return 0


if __name__ == "__main__":
    sys.exit(main())
