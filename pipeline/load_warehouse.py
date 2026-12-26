"""Load raw tables into the warehouse. dbt builds everything on top of these.

Manufacturing comes from the final mock load (master data, stock, open orders)
and the steward-corrected extract (order history). Retail comes from the M5
files. The two go to separate schemas and share nothing.
"""
from __future__ import annotations

from . import mapping
from .config import LEGACY_DB, RAW_M5, TARGET_DB, WAREHOUSE_DB, WAREHOUSE_DIR, connect, scalar

HISTORY = ["item_master", "so_header", "so_line", "po_header", "po_line", "vendor", "customer", "location"]

# Personal data stops at the warehouse door. Analysts need where demand comes
# from, not who an individual is or which house they live in.
MASKED = {
    "sap_kna1": "REPLACE (CASE WHEN KTOKD = 'ZCON' THEN NULL ELSE NAME1 END AS NAME1, "
                "CASE WHEN KTOKD = 'ZCON' THEN NULL ELSE NAME2 END AS NAME2, "
                "CASE WHEN KTOKD = 'ZCON' THEN NULL ELSE STRAS END AS STRAS, "
                "CASE WHEN KTOKD = 'ZCON' THEN NULL ELSE PSTLZ END AS PSTLZ)",
    "hist_customer": "REPLACE (CASE WHEN customer_type = 'PERSON' THEN NULL ELSE name END AS name, "
                     "NULL::VARCHAR AS account_no, "
                     "CASE WHEN customer_type = 'PERSON' THEN NULL ELSE address_line1 END AS address_line1, "
                     "CASE WHEN customer_type = 'PERSON' THEN round(latitude, 1) ELSE latitude END AS latitude, "
                     "CASE WHEN customer_type = 'PERSON' THEN round(longitude, 1) ELSE longitude END AS longitude, "
                     "CASE WHEN customer_type = 'PERSON' THEN NULL ELSE postal_code END AS postal_code)",
}


def load() -> dict[str, int]:
    for leftover in (WAREHOUSE_DB, WAREHOUSE_DB.with_suffix(".duckdb.wal")):
        leftover.unlink(missing_ok=True)
    con = connect(WAREHOUSE_DB)
    con.execute(f"SET temp_directory='{WAREHOUSE_DIR / 'tmp'}'")
    con.execute(f"ATTACH '{TARGET_DB}' AS tgt (READ_ONLY)")
    con.execute(f"ATTACH '{LEGACY_DB}' AS src (READ_ONLY)")
    con.execute("CREATE SCHEMA raw_mfg")
    con.execute("CREATE SCHEMA raw_retail")

    counts: dict[str, int] = {}

    def make(schema: str, table: str, sql: str) -> None:
        con.execute(f"CREATE TABLE {schema}.{table} AS {sql}")
        counts[f"{schema}.{table}"] = scalar(con, f"SELECT count(*) FROM {schema}.{table}")

    for table in mapping.TABLES:
        name = f"sap_{table.name.lower()}"
        make("raw_mfg", name, f"SELECT * {MASKED.get(name, '')} FROM tgt.mock3.{table.name}")
    for table in HISTORY:
        name = f"hist_{table}"
        make("raw_mfg", name, f"SELECT * {MASKED.get(name, '')} FROM tgt.stage3.{table}")
    make("raw_mfg", "hist_work_order", 'SELECT * FROM src.aw."WorkOrder"')
    make("raw_mfg", "hist_product_cost", 'SELECT ProductID AS item_id, CAST(StartDate AS DATE) AS valid_from, '
                                         'CAST(EndDate AS DATE) AS valid_to, StandardCost AS standard_cost '
                                         'FROM src.aw."ProductCostHistory"')
    make("raw_mfg", "ref_territory", 'SELECT TerritoryID AS territory_id, Name AS territory, '
                                     'trim(CountryRegionCode) AS country, "Group" AS region_group '
                                     'FROM src.aw."SalesTerritory"')

    def csv(name: str) -> str:
        return f"read_csv('{RAW_M5 / name}', header=true, nullstr='NA', sample_size=-1)"

    make("raw_retail", "calendar", f"SELECT * FROM {csv('calendar.csv')}")
    make("raw_retail", "sell_prices", f"SELECT * FROM {csv('sell_prices.csv')}")
    # The evaluation file (d_1..d_1941) plus the 28 held-out days (d_1942..d_1969).
    make("raw_retail", "sales_wide", f"SELECT * FROM read_csv('{RAW_M5 / 'sales_train_evaluation.csv'}', header=true)")
    make("raw_retail", "sales_holdout_wide",
         f"SELECT * FROM read_csv('{RAW_M5 / 'sales_test_evaluation.csv'}', header=true)")
    make("raw_retail", "m5_weights", f"SELECT * FROM {csv('weights_evaluation.csv')}")
    con.close()
    return counts


if __name__ == "__main__":
    for name, count in load().items():
        print(f"  {name:40s}{count:>12,}")
