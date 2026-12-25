"""Paths, shared settings and the DuckDB connection used by every step."""
from __future__ import annotations

import os
from pathlib import Path

import duckdb

ROOT = Path(__file__).resolve().parents[1]
DATA = ROOT / "data"
RAW_AW = DATA / "raw" / "adventureworks" / "csv"
RAW_M5 = DATA / "raw" / "m5" / "csv"
WAREHOUSE_DIR = DATA / "warehouse"
OUTPUTS = ROOT / "outputs"
DOCS = ROOT / "docs"

LEGACY_DB = WAREHOUSE_DIR / "legacy.duckdb"      # the "old ERP"
TARGET_DB = WAREHOUSE_DIR / "target.duckdb"      # SAP-style load target
WAREHOUSE_DB = WAREHOUSE_DIR / "warehouse.duckdb"  # dbt warehouse

# Cap resource use so a run never starves the machine it is on.
THREADS = int(os.environ.get("SCIP_THREADS", "6"))
MEMORY_LIMIT = os.environ.get("SCIP_MEMORY_LIMIT", "8GB")

# Fixed seed: every run produces the same injected errors and model results.
SEED = int(os.environ.get("SCIP_SEED", "20261225"))

# The migration is run "as of" this date. AdventureWorks purchase and sales
# history ends in mid 2025, so open items are judged against this cutover date.
CUTOVER_DATE = "2025-07-01"

COMPANY_CODE = "1000"
PLANT = "1000"
SALES_ORG = "1000"


def connect(path: Path, read_only: bool = False) -> duckdb.DuckDBPyConnection:
    path.parent.mkdir(parents=True, exist_ok=True)
    con = duckdb.connect(str(path), read_only=read_only)
    con.execute(f"SET threads={THREADS}")
    con.execute(f"SET memory_limit='{MEMORY_LIMIT}'")
    return con


def scalar(con: duckdb.DuckDBPyConnection, sql: str, params: list | None = None):
    """First column of the first row. Drains the result, which DuckDB 2 requires."""
    rows = con.execute(sql, params or []).fetchall()
    return rows[0][0] if rows else None
