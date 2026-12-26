"""Mock loads and reconciliation (FR-05, FR-06)."""
from __future__ import annotations

import shutil

import duckdb
import pandas as pd
import pytest

from pipeline import gates, mapping
from pipeline.config import OUTPUTS, TARGET_DB

FOLDER = OUTPUTS / "migration"
pytestmark = pytest.mark.skipif(not (FOLDER / "mock_summary.csv").exists() or not TARGET_DB.exists(),
                                reason="run the pipeline first")
MOCKS = (1, 2, 3)


def table(name: str) -> pd.DataFrame:
    return pd.read_csv(FOLDER / f"{name}.csv")


@pytest.fixture(scope="module")
def target():
    con = duckdb.connect(str(TARGET_DB), read_only=True)
    yield con
    con.close()


def test_every_source_row_is_accounted_for():
    b = table("balance")
    expected = (b.source_rows - b.merged - b.duplicates_removed - b.steward_removed + b.restored
                - b.rejected - b.left_scope)
    assert (expected - b.loaded == b.unexplained).all()
    assert (b.unexplained == 0).all()
    assert set(b["mock"]) == set(MOCKS)


def test_control_totals_bridge_from_legacy_to_loaded():
    c = table("control")
    bridged = c.legacy_value + c.cleansing_change + c.steward_change + c.rejected_change
    assert (bridged - c.expected_loaded).abs().max() < 0.01
    assert c.load_difference.abs().max() <= 0.01


def test_accuracy_improves_with_each_mock_and_meets_the_target():
    s = table("mock_summary").set_index("mock")
    assert s.field_accuracy_pct.is_monotonic_increasing
    assert s.open_findings.is_monotonic_decreasing
    assert s.field_accuracy_pct[3] >= 99.9                     # objective O3
    assert s.open_reject_findings[3] == 0


@pytest.mark.parametrize("mock", MOCKS)
def test_loaded_tables_have_no_orphans(target, mock):
    links = [("MAST", "MATNR", "MARA", "MATNR"), ("STPO", "IDNRK", "MARA", "MATNR"),
             ("MAST", "STLNR", "STKO", "STLNR"), ("STPO", "STLNR", "STKO", "STLNR"),
             ("MARD", "MATNR", "MARA", "MATNR"), ("EINA", "MATNR", "MARA", "MATNR"),
             ("EINA", "LIFNR", "LFA1", "LIFNR"), ("EKKO", "LIFNR", "LFA1", "LIFNR"),
             ("EKPO", "EBELN", "EKKO", "EBELN"), ("EKPO", "MATNR", "MARA", "MATNR"),
             ("VBAK", "KUNNR", "KNA1", "KUNNR"), ("VBAP", "VBELN", "VBAK", "VBELN"),
             ("VBAP", "MATNR", "MARA", "MATNR")]
    for child, column, parent, key in links:
        orphans = target.execute(f"SELECT count(*) FROM mock{mock}.{child} c WHERE NOT EXISTS "
                                 f"(SELECT 1 FROM mock{mock}.{parent} p WHERE p.{key} = c.{column})").fetchall()[0][0]
        assert orphans == 0, f"mock{mock}: {orphans} rows of {child}.{column} have no {parent}"


def test_load_files_hold_the_same_rows_as_the_final_tables(target):
    for t in mapping.TABLES:
        path = OUTPUTS / "load_files" / "mock3" / f"{t.name}.csv"
        in_file = duckdb.execute("SELECT count(*) FROM read_csv(?, header = true, all_varchar = true)",
                                 [str(path)]).fetchall()[0][0]
        assert in_file == target.execute(f"SELECT count(*) FROM mock3.{t.name}").fetchall()[0][0], t.name


@pytest.mark.parametrize("file, column, value", [
    ("balance", "unexplained", 1), ("control", "load_difference", 5.0), ("mock_summary", "open_reject_findings", 2)])
def test_the_gate_stops_a_run_that_does_not_reconcile(tmp_path, monkeypatch, file, column, value):
    folder = tmp_path / "migration"
    folder.mkdir()
    for name in ("balance", "control", "mock_summary"):
        shutil.copy(FOLDER / f"{name}.csv", folder / f"{name}.csv")
    monkeypatch.setattr(gates, "OUTPUTS", tmp_path)
    assert gates.failures() == []
    frame = pd.read_csv(folder / f"{file}.csv")
    frame.loc[frame.index[-1], column] = value
    frame.to_csv(folder / f"{file}.csv", index=False)
    assert len(gates.failures()) == 1
