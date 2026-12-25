"""Star-schema CSV files for Power BI Desktop or Looker Studio.

One file per table, taken from the warehouse marts. Individual customers carry
no name (they were masked before the warehouse was loaded).
"""
from __future__ import annotations

from .config import OUTPUTS, ROOT, WAREHOUSE_DB, connect

TARGET = ROOT / "dashboards" / "powerbi" / "data"  # also used by Looker Studio

TABLES = {
    "dim_date": """
        SELECT CAST(d AS DATE) AS date, year(d) AS year, month(d) AS month_number, strftime(d, '%b') AS month_name,
               strftime(d, '%Y-%m') AS year_month, quarter(d) AS quarter
        FROM range(DATE '2011-01-01', DATE '2026-01-01', INTERVAL 1 DAY) AS t(d) ORDER BY 1""",
    "dim_material": """
        SELECT material_id, description, material_type, procurement_type, category, subcategory,
               standard_cost, list_price, reorder_point, safety_stock
        FROM mfg_marts.dim_material ORDER BY 1""",
    "dim_vendor": """
        SELECT vendor_id, vendor_name, city, region, country, credit_rating, is_preferred, is_blocked,
               latitude, longitude
        FROM mfg_marts.dim_vendor ORDER BY 1""",
    "dim_customer": """
        SELECT customer_id, customer_type, store_name, city, region, country, territory, latitude, longitude
        FROM mfg_marts.dim_customer ORDER BY 1""",
    "fact_sales": """
        SELECT so_line_id, sales_order_id, material_id, customer_id, order_date, ship_date, is_online,
               quantity, net_amount, gross_margin, shipped_on_time
        FROM mfg_marts.fct_sales_order_line ORDER BY 1""",
    "fact_purchase": """
        SELECT po_line_id, purchase_order_id, material_id, vendor_id, order_date, quantity, amount,
               received_qty, rejected_qty, is_complete, is_open, shipped_on_time
        FROM mfg_marts.fct_purchase_order_line ORDER BY 1""",
    "fact_inventory": """
        SELECT material_id, storage_location_name, quantity, stock_value
        FROM mfg_marts.fct_inventory ORDER BY 1, 2""",
    "mfg_sales_month": """
        SELECT month, category, territory, channel, units, round(revenue, 2) AS revenue,
               round(gross_margin, 2) AS gross_margin
        FROM mfg_marts.mart_monthly_sales ORDER BY ALL""",
    "fact_retail_month": """
        SELECT month, store_id, state_id, cat_id, dept_id, units, round(revenue, 2) AS revenue
        FROM retail_marts.mart_store_month ORDER BY ALL""",
}


def run() -> dict:
    TARGET.mkdir(parents=True, exist_ok=True)
    con = connect(WAREHOUSE_DB, read_only=True)
    counts = {}
    for name, sql in TABLES.items():
        path = TARGET / f"{name}.csv"
        con.execute(f"COPY ({sql}) TO '{str(path).replace(chr(39), chr(39) * 2)}' (HEADER, DELIMITER ',')")
        counts[name] = con.execute(f"SELECT count(*) FROM ({sql})").fetchall()[0][0]
    con.close()

    # Forecast against actual, for a line chart.
    import pandas as pd
    daily = pd.read_csv(OUTPUTS / "forecast" / "daily_total.csv")
    daily[["date", "actual", "forecast"]].to_csv(TARGET / "fact_forecast_daily.csv", index=False)
    counts["fact_forecast_daily"] = len(daily)
    return counts


if __name__ == "__main__":
    print(run())
