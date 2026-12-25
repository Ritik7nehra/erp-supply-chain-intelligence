"""Reconciliation workbook and cutover checklist.

Totals, differences and pass/fail results are written as Excel formulas over the
detail rows, so a reviewer can trace and change them.
"""
from __future__ import annotations

import datetime as dt

import pandas as pd
from openpyxl import Workbook
from openpyxl.chart import BarChart, Reference
from openpyxl.formatting.rule import CellIsRule, ColorScaleRule
from openpyxl.styles import Alignment, PatternFill
from openpyxl.worksheet.datavalidation import DataValidation

from .config import CUTOVER_DATE, OUTPUTS
from .dq_rules import RULES
from .excel_common import INPUT_FILL, font, note, write_table

GREEN = PatternFill("solid", fgColor="D7F0D9")
RED = PatternFill("solid", fgColor="F8D2CF")


def _read(name: str) -> pd.DataFrame:
    return pd.read_csv(OUTPUTS / "migration" / name, keep_default_na=False)


def _rows(frame: pd.DataFrame, columns: list[str]) -> list[list]:
    return [[None if v == "" else v for v in row] for row in frame[columns].astype(object).values.tolist()]


def _pass_fail(ws, ref: str) -> None:
    ws.conditional_formatting.add(ref, CellIsRule(operator="equal", formula=['"PASS"'], fill=GREEN))
    ws.conditional_formatting.add(ref, CellIsRule(operator="equal", formula=['"FAIL"'], fill=RED))


def reconciliation() -> str:
    balance, control, card = _read("balance.csv"), _read("control.csv"), _read("scorecard.csv")
    summary, rejects = _read("mock_summary.csv"), _read("rejects.csv")
    findings = _read("open_findings_mock3.csv")
    detection = pd.read_csv(OUTPUTS / "detection_by_type.csv")

    wb = Workbook()

    # ---------------------------------------------------------------- read me
    ws = wb.active
    ws.title = "Read me"
    lines = [
        "Migration reconciliation: AdventureWorks legacy extract to SAP-style tables",
        "",
        "Summary        the three mock loads side by side (all figures are formulas over the other sheets)",
        "Row balance    every source row accounted for; column J must be 0",
        "Value bridge   each control total from legacy to loaded, step by step",
        "DQ scorecard   pass rate of each data quality rule at each mock load",
        "Error detection share of deliberately injected errors the rules caught",
        "Open findings  what is still flagged after mock 3 and needs a signed waiver",
        "Rejects        records refused by mocks 1 and 2, with reasons",
        "Sign-off       go / no-go checks",
        "",
        "Assumptions",
        "1. Source errors were injected on purpose into a copy of the sample data. None are real company errors.",
        "2. The data steward is simulated: flagged records are corrected from the undamaged extract.",
        "3. 'True value' is the undamaged extract put through the same load. A real migration never has this.",
        f"4. Open orders are judged as of the cutover date {CUTOVER_DATE}.",
    ]
    for i, text in enumerate(lines, start=1):
        note(ws, f"A{i}", text, bold=i in (1, 12), size=14 if i == 1 else 10)
    ws.column_dimensions["A"].width = 110

    # ------------------------------------------------------------ row balance
    bal = wb.create_sheet("Row balance")
    headers = ["Mock", "Object", "Source rows", "Merged", "Duplicates removed", "Removed by steward",
               "Re-entered", "Rejected", "Left open scope", "Unexplained", "Loaded"]
    data = _rows(balance, ["mock", "object", "source_rows", "merged", "duplicates_removed", "steward_removed",
                           "restored", "rejected", "left_scope"])
    for i, (row, loaded) in enumerate(zip(data, balance.loaded), start=2):
        row.extend([f"=C{i}-D{i}-E{i}-F{i}+G{i}-H{i}-I{i}-K{i}", int(loaded)])
    last_bal = write_table(bal, headers, data)
    bal.freeze_panes = "C2"
    bal.conditional_formatting.add(f"J2:J{last_bal}",
                                   CellIsRule(operator="notEqual", formula=["0"], fill=RED))

    # ------------------------------------------------------------ value bridge
    val = wb.create_sheet("Value bridge")
    headers = ["Mock", "Control total", "Legacy value", "Cleansing change", "Steward change",
               "Rejected change", "Expected loaded", "Loaded value", "Load difference", "True value",
               "Gap to true"]
    data = []
    for i, r in enumerate(control.itertuples(), start=2):
        data.append([r.mock, r.control_total, r.legacy_value, r.cleansing_change, r.steward_change,
                     r.rejected_change, f"=C{i}+D{i}+E{i}+F{i}", r.loaded_value, f"=ROUND(H{i}-G{i},2)",
                     r.true_value, f"=ROUND(H{i}-J{i},2)"])
    number = "#,##0;(#,##0);-"
    money = {h: number for h in headers[2:]}
    last_val = write_table(val, headers, data, formats=money, widths={h: 17 for h in headers[2:]})
    val.freeze_panes = "C2"
    val.conditional_formatting.add(f"I2:I{last_val}",
                                   CellIsRule(operator="notEqual", formula=["0"], fill=RED))

    # ------------------------------------------------------------ DQ scorecard
    dqs = wb.create_sheet("DQ scorecard")
    base = card[card.mock == 1].set_index("rule_id")
    headers = ["Rule", "Table", "What it checks", "Dimension", "Severity",
               "Records M1", "Failed M1", "Pass M1", "Records M2", "Failed M2", "Pass M2",
               "Records M3", "Failed M3", "Pass M3"]
    data = []
    for i, rule in enumerate(RULES, start=2):
        row = [rule.id, rule.table, rule.name, rule.dimension, rule.severity]
        for mock, (rec, fail) in zip((1, 2, 3), (("F", "G"), ("I", "J"), ("L", "M"))):
            r = card[(card.mock == mock) & (card.rule_id == rule.id)].iloc[0]
            row += [int(r.records), int(r.failed), f"=IF({rec}{i}=0,1,1-{fail}{i}/{rec}{i})"]
        data.append(row)
    assert len(base) == len(RULES)
    last_dq = write_table(dqs, headers, data, formats={f"Pass M{m}": "0.0%" for m in (1, 2, 3)},
                          widths={"What it checks": 58, "Rule": 9})
    for col in ("H", "K", "N"):
        dqs.conditional_formatting.add(f"{col}2:{col}{last_dq}", ColorScaleRule(
            start_type="num", start_value=0.95, start_color="F8D2CF",
            end_type="num", end_value=1, end_color="D7F0D9"))
    dqs.freeze_panes = "D2"

    # --------------------------------------------------------- error detection
    det = wb.create_sheet("Error detection")
    headers = ["Error type", "Difficulty designed in", "Injected", "Caught", "Caught %"]
    data = [[r.error_type, r.expected, int(r.injected), int(r.caught), f"=IF(C{i}=0,0,D{i}/C{i})"]
            for i, r in enumerate(detection.itertuples(), start=2)]
    last_det = write_table(det, headers, data, formats={"Caught %": "0.0%"})
    total = last_det + 1
    for col, value in zip("ABCDE", ["All types", None, f"=SUM(C2:C{last_det})", f"=SUM(D2:D{last_det})",
                                    f"=D{total}/C{total}"]):
        det[f"{col}{total}"] = value
        det[f"{col}{total}"].font = font(bold=True)
    det[f"E{total}"].number_format = "0.0%"
    note(det, f"A{total + 2}", "The rules and the injector were written by the same author, so this shows coverage "
                               "of the designed error types, not a real-world detection rate.", italic=True)

    # ----------------------------------------------------------- open findings
    opn = wb.create_sheet("Open findings")
    names = {r.id: r.name for r in RULES}
    data = [[r.rule_id, names[r.rule_id], r.table_name, str(r.record_key), r.severity, None]
            for r in findings.itertuples()]
    write_table(opn, ["Rule", "What it checks", "Table", "Record key", "Severity", "Waived by (sign here)"],
                data, widths={"What it checks": 58, "Waived by (sign here)": 26})
    opn.freeze_panes = "A2"

    rej = wb.create_sheet("Rejects")
    last_rej = write_table(rej, ["Mock", "Table", "Record key", "Reason", "Rows"],
                           [[r.mock, r.table_name, str(r.record_key), r.reason, r.rows]
                            for r in rejects.itertuples()], widths={"Reason": 60})
    rej.freeze_panes = "A2"
    rej.auto_filter.ref = f"A1:E{last_rej}"

    # ----------------------------------------------------------------- summary
    top = wb.create_sheet("Summary", 1)
    bal_range = lambda col: f"'Row balance'!${col}$2:${col}${last_bal}"  # noqa: E731
    headers = ["Measure", "Mock 1: as is", "Mock 2: cleansing", "Mock 3: steward + count"]
    measures = [
        ("Source rows", lambda m: f"=SUMIFS({bal_range('C')},{bal_range('A')},{m})", "#,##0"),
        ("Loaded rows", lambda m: f"=SUMIFS({bal_range('K')},{bal_range('A')},{m})", "#,##0"),
        ("Rejected rows", lambda m: f"=SUMIFS({bal_range('H')},{bal_range('A')},{m})", "#,##0;-#,##0;0"),
        ("Unexplained rows", lambda m: f"=SUMIFS({bal_range('J')},{bal_range('A')},{m})", "#,##0;-#,##0;0"),
        ("Records missing vs true", lambda m: int(summary.missing_records[m - 1]), "#,##0;-#,##0;0"),
        ("Wrong field values vs true", lambda m: int(summary.wrong_fields[m - 1]), "#,##0;-#,##0;0"),
        ("Field accuracy", lambda m: float(summary.field_accuracy_pct[m - 1]) / 100, "0.000%"),
    ]
    data = [[label, *[make(m) for m in (1, 2, 3)]] for label, make, _ in measures]
    last_top = write_table(top, headers, data, widths={"Measure": 30, headers[1]: 18, headers[2]: 18,
                                                       headers[3]: 24})
    for r, (_, _, fmt) in enumerate(measures, start=2):
        for col in "BCD":
            top[f"{col}{r}"].number_format = fmt
    chart = BarChart()
    chart.title, chart.style, chart.height, chart.width = "Rejected rows by mock load", 10, 7, 16
    chart.add_data(Reference(top, min_col=2, max_col=4, min_row=4), from_rows=True)
    chart.set_categories(Reference(top, min_col=2, max_col=4, min_row=1))
    chart.legend = None
    chart.roundedCorners = False
    chart.title.overlay = False
    chart.x_axis.delete = False
    chart.y_axis.delete = False
    top.add_chart(chart, f"A{last_top + 3}")

    # ---------------------------------------------------------------- sign-off
    sign = wb.create_sheet("Sign-off")
    checks = [
        ("Every source row is accounted for in mock 3",
         f"=IF(SUMPRODUCT(({bal_range('A')}=3)*ABS({bal_range('J')}))=0,\"PASS\",\"FAIL\")"),
        ("Loaded totals equal the accepted staging totals (all mocks)",
         f"=IF(SUMPRODUCT(ABS('Value bridge'!$I$2:$I${last_val}))<0.01,\"PASS\",\"FAIL\")"),
        ("No rows rejected in mock 3", "=IF(Summary!D4=0,\"PASS\",\"FAIL\")"),
        ("No reject-level findings open after mock 3",
         "=IF(COUNTIF('Open findings'!$E:$E,\"reject\")=0,\"PASS\",\"FAIL\")"),
        ("Mock 3 stock quantity matches the true value",
         f"=IF(SUMPRODUCT(('Value bridge'!$A$2:$A${last_val}=3)*('Value bridge'!$B$2:$B${last_val}="
         f"\"Stock quantity\")*'Value bridge'!$K$2:$K${last_val})=0,\"PASS\",\"FAIL\")"),
        ("Field accuracy in mock 3 is at least 99.9%", "=IF(Summary!D8>=0.999,\"PASS\",\"FAIL\")"),
        ("Every open warning has a named waiver",
         f"=IF(COUNTA('Open findings'!$F$2:$F${len(findings) + 1})>={len(findings)},\"PASS\",\"FAIL\")"),
    ]
    last_sign = write_table(sign, ["Check", "Result"], [list(c) for c in checks],
                            widths={"Check": 62, "Result": 12})
    _pass_fail(sign, f"B2:B{last_sign}")
    decision = last_sign + 2
    sign[f"A{decision}"] = "Go / no-go"
    sign[f"B{decision}"] = f"=IF(COUNTIF(B2:B{last_sign},\"FAIL\")=0,\"GO\",\"NO-GO\")"
    for col in "AB":
        sign[f"{col}{decision}"].font = font(bold=True, size=12)
    note(sign, f"A{decision + 2}", "The waiver check fails until business owners fill column F of 'Open findings'. "
                                   "That is intended: nobody has signed yet.", italic=True)

    path = OUTPUTS / "reconciliation.xlsx"
    wb.save(path)
    return str(path)


# (phase, task, owner role, days from go-live, hours, depends on, evidence, gate)
CUTOVER = [
    ("Prepare", "Freeze the source-to-target mapping and DQ rules", "Data lead", -20, 4, "", "Signed mapping", "No"),
    ("Prepare", "Run mock load 1 and publish the reject list", "Migration developer", -18, 8, "1", "Reject list", "No"),
    ("Prepare", "Run mock load 2 with cleansing rules", "Migration developer", -12, 8, "2", "Scorecard", "No"),
    ("Prepare", "Business owners correct flagged records", "Data stewards", -10, 24, "3", "Correction log", "No"),
    ("Prepare", "Run mock load 3 and reconcile", "Migration developer", -6, 8, "4", "Reconciliation", "Yes"),
    ("Prepare", "Count the top 5% of stock lines by value and quantity", "Warehouse lead", -5, 12, "4",
     "Count sheets", "Yes"),
    ("Prepare", "Engineering review of BOMs for top-selling assemblies", "Engineering lead", -5, 8, "4",
     "Signed BOM list", "No"),
    ("Prepare", "Pricing review of the sales price list", "Commercial lead", -5, 4, "4", "Signed price list", "No"),
    ("Freeze", "Stop master data changes in the legacy system", "Data stewards", -2, 1, "5", "Change freeze notice",
     "Yes"),
    ("Freeze", "Close or cancel stale purchase orders", "Procurement lead", -2, 4, "9", "PO closure list", "No"),
    ("Freeze", "Stop goods movements and take the final extract", "Warehouse lead", 0, 2, "10", "Extract row counts",
     "Yes"),
    ("Load", "Load work centres, materials and valuation (CRHD, MARA, MARC, MBEW)", "Migration developer", 0, 2,
     "11", "Load log", "No"),
    ("Load", "Load vendors, customers and price conditions (LFA1, KNA1, KONP)", "Migration developer", 0, 2, "12",
     "Load log", "No"),
    ("Load", "Load info records, BOMs and routings (EINA, STKO, PLKO)", "Migration developer", 0, 2, "13",
     "Load log", "No"),
    ("Load", "Load stock balances, then open purchase and sales orders", "Migration developer", 0, 3, "14",
     "Load log", "No"),
    ("Validate", "Reconcile row counts and control totals", "Data lead", 0, 2, "15", "Signed reconciliation", "Yes"),
    ("Validate", "Smoke test: create a PO, receive goods, ship a sales order", "Business testers", 0, 3, "16",
     "Test evidence", "Yes"),
    ("Go / no-go", "Steering decision to go live or roll back", "Project sponsor", 0, 1, "17", "Decision record",
     "Yes"),
    ("Hypercare", "Daily data quality scorecard and defect triage", "Data lead", 1, 2, "18", "Scorecard", "No"),
    ("Hypercare", "Make the legacy system read only", "IT operations", 14, 1, "19", "Access change", "No"),
]


def cutover_checklist() -> str:
    wb = Workbook()
    ws = wb.active
    ws.title = "Cutover"
    note(ws, "A1", "Cutover checklist", bold=True, size=14)
    note(ws, "A2", "Go-live date (edit the yellow cell):")
    ws["C2"] = dt.date.fromisoformat(CUTOVER_DATE)
    ws["C2"].number_format = "yyyy-mm-dd"
    ws["C2"].fill = INPUT_FILL
    ws["C2"].font = font(color="0000FF")
    headers = ["#", "Phase", "Task", "Owner", "Days from go-live", "Planned date", "Hours", "Depends on",
               "Evidence", "Gate", "Status"]
    rows = [[i, phase, task, owner, offset, f"=$C$2+E{i + 4}", hours, depends, evidence, gate, "Not started"]
            for i, (phase, task, owner, offset, hours, depends, evidence, gate) in enumerate(CUTOVER, start=1)]
    last = write_table(ws, headers, rows, top=4, formats={"Planned date": "yyyy-mm-dd"},
                       widths={"#": 5, "Task": 66, "Owner": 20, "Planned date": 14, "Evidence": 24, "Status": 14})
    status = DataValidation(type="list", formula1='"Not started,In progress,Done,Blocked"', allow_blank=False)
    ws.add_data_validation(status)
    status.add(f"K5:K{last}")
    for row in ws.iter_rows(min_row=5, max_row=last, min_col=3, max_col=3):
        row[0].alignment = Alignment(wrap_text=True, vertical="top")
    ws.conditional_formatting.add(f"K5:K{last}", CellIsRule(operator="equal", formula=['"Done"'], fill=GREEN))
    ws.conditional_formatting.add(f"K5:K{last}", CellIsRule(operator="equal", formula=['"Blocked"'], fill=RED))
    note(ws, f"A{last + 2}", "Gates still open")
    ws[f"E{last + 2}"] = f"=COUNTIFS(J5:J{last},\"Yes\",K5:K{last},\"<>Done\")"
    ws[f"E{last + 2}"].font = font(bold=True)
    ws.freeze_panes = "C5"
    ws.page_setup.orientation = "landscape"
    ws.page_setup.fitToWidth, ws.page_setup.fitToHeight = 1, 0
    ws.sheet_properties.pageSetUpPr.fitToPage = True

    path = OUTPUTS / "cutover_checklist.xlsx"
    wb.save(path)
    return str(path)


if __name__ == "__main__":
    print(reconciliation())
    print(cutover_checklist())
