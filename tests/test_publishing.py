"""Nothing that goes into the public repository names an individual customer."""
from __future__ import annotations

import csv
import subprocess

import duckdb
import pytest
from openpyxl import load_workbook

from pipeline.config import LEGACY_DB, ROOT

SHIPPED_LENGTH = 35  # SAP name and street fields hold 35 characters


def publishable(*patterns: str):
    """Files Git holds or would add: ignored files stay on this computer."""
    done = subprocess.run(["git", "ls-files", "-z", "--cached", "--others", "--exclude-standard", "--", *patterns],
                          cwd=ROOT, capture_output=True, text=True)
    if done.returncode:
        pytest.skip("not a Git checkout")
    return [ROOT / name for name in done.stdout.split("\0") if name and (ROOT / name).exists()]


@pytest.fixture(scope="module")
def private_values() -> set[str]:
    """Names, account numbers and street lines that belong only to individuals."""
    if not LEGACY_DB.exists():
        pytest.skip("run the pipeline first")
    con = duckdb.connect(str(LEGACY_DB), read_only=True)

    def column(sql: str) -> set[str]:
        values = {row[0] for row in con.execute(sql).fetchall() if row[0]}
        return values | {value[:SHIPPED_LENGTH] for value in values}

    mine, others = set(), set()
    for field in ("name", "account_no", "address_line1"):
        mine |= column(f"SELECT {field} FROM erp.customer WHERE customer_type = 'PERSON'")
        others |= column(f"SELECT {field} FROM erp.customer WHERE customer_type <> 'PERSON'")
    others |= column("SELECT name FROM erp.vendor") | column("SELECT address_line1 FROM erp.vendor")
    con.close()
    return mine - others


def test_no_committed_table_holds_an_individuals_details(private_values):
    for path in publishable("*.csv"):
        with open(path, newline="", encoding="utf-8-sig", errors="replace") as handle:
            cells = {cell for row in csv.reader(handle) for cell in row}
        found = cells & private_values
        assert not found, f"{path.relative_to(ROOT)} holds {len(found)} private values"


def test_no_committed_workbook_holds_an_individuals_details(private_values):
    for path in publishable("*.xlsx"):
        book = load_workbook(path, read_only=True)
        cells = {str(cell) for sheet in book for row in sheet.iter_rows(values_only=True) for cell in row if cell}
        book.close()
        assert not cells & private_values, f"a person's details are in {path.relative_to(ROOT)}"


def test_the_files_the_code_reads_are_not_ignored():
    """A fresh clone once lost these to a `data/` line in .gitignore."""
    names = {path.relative_to(ROOT).as_posix() for path in publishable("triage/data", "pipeline", "dbt/models")}
    assert {"triage/data/dev.csv", "triage/data/test.csv"} <= names
