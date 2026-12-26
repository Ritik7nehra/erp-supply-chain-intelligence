"""Workbooks and dashboard (FR-07, FR-13)."""
from __future__ import annotations

import json
import re

import duckdb
import pytest
from openpyxl import load_workbook

from pipeline.config import LEGACY_DB, OUTPUTS, ROOT

from excel_eval import errors, evaluate

RECONCILIATION = OUTPUTS / "reconciliation.xlsx"
CHECKLIST = OUTPUTS / "cutover_checklist.xlsx"
DASHBOARD = ROOT / "dashboards" / "supply_chain_dashboard.html"


@pytest.fixture(scope="module")
def reconciliation():
    if not RECONCILIATION.exists():
        pytest.skip("run `python -m pipeline.reports_excel` first")
    return load_workbook(RECONCILIATION), evaluate(str(RECONCILIATION))


def test_no_formula_in_the_reconciliation_workbook_errors(reconciliation):
    book, values = reconciliation
    formulas_in_file = sum(isinstance(c.value, str) and c.value.startswith("=")
                           for ws in book for row in ws.iter_rows() for c in row)
    assert formulas_in_file > 100
    assert len(values) >= formulas_in_file
    assert errors(values) == []


def test_only_the_unsigned_waivers_block_go_live(reconciliation):
    book, values = reconciliation
    sheet = book["Sign-off"]
    results, decision = {}, None
    for row in range(2, sheet.max_row + 1):
        label = sheet.cell(row, 1).value
        value = values.get(("SIGN-OFF", f"B{row}"))
        if label == "Go / no-go":
            decision = value
        elif value in ("PASS", "FAIL"):
            results[label] = value
    assert len(results) >= 3
    assert [label for label, value in results.items() if value == "FAIL"] == \
        [label for label in results if "waive" in label.lower()]
    assert decision == "NO-GO"


def test_the_cutover_checklist_computes(tmp_path):
    if not CHECKLIST.exists():
        pytest.skip("run `python -m pipeline.reports_excel` first")
    values = evaluate(str(CHECKLIST))
    assert values and errors(values) == []


def dashboard_data() -> dict:
    page = DASHBOARD.read_text()
    found = re.search(r'<script type="application/json"[^>]*>(.*?)</script>', page, re.S)
    assert found, "no embedded data"
    return json.loads(found.group(1), parse_constant=lambda name: pytest.fail(f"{name} in dashboard data"))


@pytest.mark.skipif(not DASHBOARD.exists(), reason="run `python -m pipeline.dashboard` first")
def test_dashboard_data_is_valid_and_complete():
    data = dashboard_data()
    assert {"manufacturing", "retail", "migration", "governance"} <= set(data)
    assert not re.search(r"""(?:src|href)\s*=\s*["']https?://""", DASHBOARD.read_text())


@pytest.mark.skipif(not DASHBOARD.exists() or not LEGACY_DB.exists(), reason="run the pipeline first")
def test_no_individual_customer_is_named_in_anything_shared():
    """NFR-03: dashboard and BI extracts carry no individual's name or account."""
    con = duckdb.connect(str(LEGACY_DB), read_only=True)
    people = con.execute("SELECT name, account_no, address_line1 FROM erp.customer "
                         "WHERE customer_type = 'PERSON'").fetchall()
    shared = con.execute("SELECT name FROM erp.customer WHERE customer_type <> 'PERSON' "
                         "UNION SELECT name FROM erp.vendor").fetchall()
    con.close()
    shared = {row[0] for row in shared}
    files = [DASHBOARD, *sorted((ROOT / "dashboards" / "powerbi" / "data").glob("*.csv"))]
    for path in files:
        text = path.read_text()
        for name, account, _ in people:
            assert account not in text, f"account number in {path.name}"
            if name not in shared:
                assert f'"{name}"' not in text and f",{name}," not in text, f"a person's name in {path.name}"
