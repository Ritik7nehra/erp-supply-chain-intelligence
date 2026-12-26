"""fct_daily_sales, loaded in two goes, ends up exactly as if it had been built in one.

A tiny warehouse stands in for the real one: two items, two stores, a few days.
(A dbt unit test cannot do this: it needs the table to exist before the first build.)
"""
from __future__ import annotations

import os
import subprocess

import duckdb
import pytest

from pipeline.config import ROOT

DBT = ROOT / ".venv" / "bin" / "dbt"
HISTORY, ARRIVING = range(1939, 1942), range(1942, 1947)


def make_raw(path) -> None:
    con = duckdb.connect(str(path))
    con.execute("CREATE SCHEMA raw_retail")
    for table, days in (("sales_wide", HISTORY), ("sales_holdout_wide", ARRIVING)):
        units = ", ".join(f"(i * 100 + s * 10 + {day} % 10) AS d_{day}" for day in days)
        con.execute(f"CREATE TABLE raw_retail.{table} AS SELECT 'item_' || i AS item_id, 'store_' || s AS store_id, "
                    f"{units} FROM range(2) a(i), range(2) b(s)")
    con.close()


def build(folder, warehouse, arrived_through: int, *extra: str) -> list[tuple]:
    subprocess.run([str(DBT), "run", "--select", "stg_sales_history", "stg_sales_arriving", "fct_daily_sales",
                    "--vars", f"{{arrived_through: {arrived_through}}}", "--target-path", str(folder / "target"),
                    "--log-path", str(folder / "logs"), *extra],
                   cwd=ROOT / "dbt", env=os.environ | {"SCIP_WAREHOUSE": str(warehouse), "DBT_PROFILES_DIR": "."},
                   check=True, capture_output=True)
    con = duckdb.connect(str(warehouse), read_only=True)
    rows = con.execute("SELECT * FROM retail_marts.fct_daily_sales ORDER BY store_id, item_id, day_index").fetchall()
    con.close()
    return rows


@pytest.mark.skipif(not DBT.exists(), reason="run `make setup-core` first")
def test_two_loads_give_the_same_table_as_one_full_build(tmp_path):
    warehouse = tmp_path / "tiny.duckdb"
    make_raw(warehouse)

    first = build(tmp_path, warehouse, 1943)
    assert {row[2] for row in first} == set(range(1939, 1944))

    second = build(tmp_path, warehouse, 1946)  # an ordinary run: only the new days
    assert {row[2] for row in second} == set(range(1939, 1947))
    assert len(second) == 4 * 8, "a day was loaded twice"
    assert build(tmp_path, warehouse, 1946) == second, "a run with nothing new changed the table"
    assert build(tmp_path, warehouse, 1946, "--full-refresh") == second
    assert all(row[4] == (row[2] > 1941) for row in second)
