"""Write tests/hand_check.xlsx, a formula-only workbook:  uv run python src/build_hand_check.py

Every price is worked out step by step in spreadsheet formulas that never call the Python engine.
LibreOffice recalculates the file so tests/test_hand_check.py can compare the two.
"""
from __future__ import annotations

import subprocess
import sys
import tempfile
from pathlib import Path

from openpyxl import Workbook
from openpyxl.styles import Font, PatternFill

from glp1.model import ROOT, load_config, load_life_table

HEAD = ["Policy year k", "Age", "Calendar year", "q from SSA table", "Ramp", "q after cut", "Alive at start, base",
        "Alive at start, with drugs", "Discount, start of year", "Discount, end of year", "PV of deaths, base",
        "PV of deaths, with drugs", "PV of 1 a year, base", "PV of 1 a year, with drugs"]


def sheet(ws, title, age, n, q, cfg):
    p, r = cfg["pricing"], cfg["ramp"]
    bold, inp = Font(bold=True), PatternFill("solid", fgColor="FFF3E0")
    ws["A1"] = title
    ws["A1"].font = Font(bold=True, size=13)
    inputs = [("Interest rate", p["interest"]), ("Cut in death rates by 2045", 0.035), ("Issue year", p["issue_year"]),
              ("Ramp starts", r["start_year"]), ("Ramp ends", r["target_year"]), ("Term benefit", p["term_benefit"]),
              ("Annuity income a year", p["annuity_income"])]
    for i, (label, v) in enumerate(inputs, 3):
        ws.cell(i, 1, label)
        c = ws.cell(i, 2, v)
        c.fill = inp
        c.number_format = "0.0%" if isinstance(v, float) else "0" if v < 9999 else "#,##0"
    first, last = 19, 19 + n - 1
    for j, h in enumerate(HEAD, 1):
        ws.cell(first - 1, j, h).font = bold
    for k in range(n):
        x = first + k
        ws.cell(x, 1, k), ws.cell(x, 2, age + k), ws.cell(x, 4, float(q[age + k])).__setattr__("fill", inp)
        ws.cell(x, 3, f"=$B$5+A{x}")
        ws.cell(x, 5, f"=MAX(0,MIN(1,(C{x}-$B$6)/($B$7-$B$6)))")
        ws.cell(x, 6, f"=IF(D{x}=1,1,D{x}*(1-$B$4*E{x}))")  # the closing age stays at 1
        ws.cell(x, 7, 1 if k == 0 else f"=G{x-1}*(1-D{x-1})")
        ws.cell(x, 8, 1 if k == 0 else f"=H{x-1}*(1-F{x-1})")
        ws.cell(x, 9, f"=(1+$B$3)^-A{x}")
        ws.cell(x, 10, f"=(1+$B$3)^-(A{x}+1)")
        ws.cell(x, 11, f"=G{x}*D{x}*J{x}")
        ws.cell(x, 12, f"=H{x}*F{x}*J{x}")
        ws.cell(x, 13, f"=G{x}*I{x}")
        ws.cell(x, 14, f"=H{x}*I{x}")
        for j in range(4, 15):
            ws.cell(x, j).number_format = "0.000000"
    ws["B11"], ws["C11"], ws["D11"] = "Base", "With drugs", "Change"
    lines = [("A: PV of 1 at death", "K", "L"), ("a: PV of 1 a year while alive", "M", "N")]
    for i, (label, b, s) in enumerate(lines, 12):
        ws.cell(i, 1, label)
        ws.cell(i, 2, f"=SUM({b}{first}:{b}{last})")
        ws.cell(i, 3, f"=SUM({s}{first}:{s}{last})")
    ws["A14"] = "Net level premium (benefit x A / a)" if "term" in title else "Annuity price (income x a)"
    for col in "BC":
        ws[f"{col}14"] = f"=$B$8*{col}12/{col}13" if "term" in title else f"=$B$9*{col}13"
        ws[f"{col}14"].number_format = "#,##0.00"
        ws[f"{col}14"].font = bold
    for i in (12, 13, 14):
        ws.cell(i, 4, f"=C{i}/B{i}-1").number_format = "0.00%"
        if i < 14:
            ws.cell(i, 2).number_format = ws.cell(i, 3).number_format = "0.000000"
    ws["A16"] = "Shaded cells are inputs. Everything else is a formula."
    ws.column_dimensions["A"].width = 34
    for c in "BCDEFGHIJKLMN":
        ws.column_dimensions[c].width = 17
    ws.freeze_panes = f"C{first}"


def main() -> int:
    cfg, q = load_config(), load_life_table()["q_male"].values
    wb = Workbook()
    sheet(wb.active, "20-year term insurance, man aged 45", 45, 20, q, cfg)
    wb.active.title = "Term_M45"
    sheet(wb.create_sheet("Annuity_M65"), "Life annuity, man aged 65", 65, 120 - 65, q, cfg)
    out = ROOT / "tests" / "hand_check.xlsx"
    with tempfile.TemporaryDirectory() as d:
        wb.save(Path(d) / out.name)
        subprocess.run(["soffice", "--headless", "--convert-to", "xlsx", "--outdir", str(out.parent), str(Path(d) / out.name)],
                       check=True, capture_output=True, timeout=100)
    print("wrote", out.relative_to(ROOT))
    return 0


if __name__ == "__main__":
    sys.exit(main())
