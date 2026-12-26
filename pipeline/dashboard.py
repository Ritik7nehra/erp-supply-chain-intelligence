"""Build the dashboard: one HTML file with its data inside, no server or network.

Every figure comes from the warehouse or from a result file written by an
earlier step, so the page cannot drift from the pipeline.
"""
from __future__ import annotations

import datetime as dt
import json

import pandas as pd

from .config import CUTOVER_DATE, OUTPUTS, ROOT, WAREHOUSE_DB, connect

SOURCES = ROOT / "dashboards" / "src"
ASSETS = ROOT / "dashboards" / "assets"
TARGET = ROOT / "dashboards" / "supply_chain_dashboard.html"


def records(frame: pd.DataFrame) -> list[dict]:
    return json.loads(frame.to_json(orient="records", date_format="iso"))


def columns(frame: pd.DataFrame) -> dict:
    """Column-wise form, much smaller than a list of objects for long tables."""
    return {c: json.loads(frame[c].to_json(orient="values")) for c in frame.columns}


def read_json(path):
    value = json.loads(path.read_text())
    return value[0] if isinstance(value, list) else value


def manufacturing(con) -> dict:
    def q(sql):
        return con.execute(sql).df()

    # The sample's reseller orders stop before its online orders do. Headline
    # figures use the twelve months ending at the last month that has both.
    end = q("SELECT max(month) m FROM mfg_marts.mart_monthly_sales WHERE channel = 'Reseller'").m[0].date()
    start = (end.replace(day=1) - pd.DateOffset(months=11)).date()
    window = f"order_date >= DATE '{start}' AND order_date < DATE '{end}' + INTERVAL 1 MONTH"
    head = q(f"""
        SELECT sum(net_amount) revenue, sum(gross_margin) / sum(net_amount) margin_rate,
               count(DISTINCT sales_order_id) orders
        FROM mfg_marts.fct_sales_order_line WHERE {window}""").iloc[0]
    previous = q(f"""
        SELECT sum(net_amount) revenue FROM mfg_marts.fct_sales_order_line
        WHERE order_date >= DATE '{start}' - INTERVAL 12 MONTH AND order_date < DATE '{start}'""").iloc[0]

    sales = q("""
        SELECT strftime(month, '%Y-%m') AS month, category, territory, channel,
               CAST(sum(units) AS BIGINT) units, round(sum(revenue), 0) revenue,
               round(sum(gross_margin), 0) margin
        FROM mfg_marts.mart_monthly_sales GROUP BY ALL ORDER BY ALL""")
    inventory = q("""
        SELECT stock_status AS status, count(*) AS items, round(sum(stock_value), 0) AS value
        FROM mfg_marts.mart_inventory_health GROUP BY 1 ORDER BY 1""")
    shortages = q("""
        SELECT material_id AS material, description, stock_status AS status,
               round(on_hand, 0) AS on_hand, reorder_point, round(daily_demand, 2) AS daily_demand
        FROM mfg_marts.mart_inventory_health
        WHERE stock_status IN ('Out of stock', 'Below reorder point')
        ORDER BY daily_demand DESC, material""")
    vendors = q("""
        SELECT vendor_name AS vendor, orders, round(spend, 0) AS spend,
               round(100 * rejection_rate, 2) AS rejected_pct,
               round(avg_days_to_ship, 1) AS days_to_ship
        FROM mfg_marts.mart_vendor_scorecard ORDER BY spend DESC, vendor""")
    stock_value = q("SELECT sum(stock_value) v FROM mfg_marts.fct_inventory").v[0]

    customer_points = q("""
        WITH revenue AS (
            SELECT customer_id, sum(net_amount) revenue FROM mfg_marts.fct_sales_order_line GROUP BY 1
        )
        SELECT c.city, c.region, c.country, round(avg(CAST(c.latitude AS DECIMAL(9, 6))), 1) lat,
               round(avg(CAST(c.longitude AS DECIMAL(9, 6))), 1) lon,
               count(*) customers, count(*) FILTER (WHERE c.customer_type = 'Store') stores,
               round(coalesce(sum(r.revenue), 0), 0) revenue
        FROM mfg_marts.dim_customer c LEFT JOIN revenue r USING (customer_id)
        WHERE c.latitude IS NOT NULL
        GROUP BY c.city, c.region, c.country ORDER BY revenue DESC, c.country, c.region, c.city""")
    vendor_points = q("""
        SELECT v.vendor_name AS vendor, v.city, v.region, v.country,
               round(v.latitude, 1) lat, round(v.longitude, 1) lon,
               round(coalesce(s.spend, 0), 0) spend
        FROM mfg_marts.dim_vendor v LEFT JOIN mfg_marts.mart_vendor_scorecard s USING (vendor_id)
        WHERE v.latitude IS NOT NULL ORDER BY spend DESC, vendor""")

    unmapped = q("SELECT count(*) n FROM mfg_marts.dim_customer WHERE latitude IS NULL").n[0]

    return {
        "unmapped_customers": int(unmapped),
        "window": {"start": f"{start:%Y-%m}", "end": f"{end:%Y-%m}"},
        "headline": {
            "revenue": float(head.revenue), "revenue_previous": float(previous.revenue),
            "margin_rate": float(head.margin_rate), "orders": int(head.orders),
            "stock_value": float(stock_value),
        },
        "sales": columns(sales),
        "inventory": records(inventory),
        "shortages": records(shortages),
        "vendors": records(vendors),
        "customer_points": columns(customer_points),
        "vendor_points": records(vendor_points),
    }


def retail(con) -> dict:
    store_month = con.execute("""
        SELECT strftime(month, '%Y-%m') AS month, state_id AS state, store_id AS store, cat_id AS category,
               dept_id AS department, CAST(units AS BIGINT) units, round(revenue, 0) revenue
        FROM retail_marts.mart_store_month ORDER BY ALL""").df()
    # A month is complete when the training days reach its last day.
    last_day = con.execute("""
        SELECT max(c.date) FROM retail_marts.dim_calendar c
        WHERE c.day_index IN (SELECT DISTINCT day_index FROM retail_marts.fct_daily_sales WHERE NOT is_holdout)
    """).fetchall()[0][0]
    complete = last_day if (last_day + dt.timedelta(days=1)).day == 1 else last_day.replace(day=1) - dt.timedelta(days=1)
    first_day = con.execute("SELECT min(date) FROM retail_marts.dim_calendar").fetchall()[0][0]
    opening = first_day if first_day.day == 1 else (first_day.replace(day=1) + dt.timedelta(days=32)).replace(day=1)
    return {"store_month": columns(store_month), "first_complete_month": f"{opening:%Y-%m}",
            "last_complete_month": f"{complete:%Y-%m}",
            "first_day": str(first_day), "last_day": str(last_day)}


def results() -> dict:
    forecast = OUTPUTS / "forecast"
    metrics = pd.read_csv(forecast / "metrics.csv")
    daily = pd.read_csv(forecast / "daily_total.csv")
    levels = pd.read_csv(forecast / "wrmsse_by_level.csv")
    elasticity = pd.read_csv(OUTPUTS / "elasticity" / "department_pooled.csv")
    migration = OUTPUTS / "migration"
    return {
        "forecast": {"summary": read_json(forecast / "summary.json"), "metrics": records(metrics),
                     "daily": columns(daily[["date", "actual", "forecast"]]), "levels": records(levels)},
        "elasticity": {"summary": read_json(OUTPUTS / "elasticity" / "summary.json"),
                       "departments": records(elasticity[elasticity["sample"] == "all listed weeks"])},
        "allocation": {"table": records(pd.read_csv(OUTPUTS / "allocation" / "comparison.csv")),
                       "summary": read_json(OUTPUTS / "allocation" / "summary.json")},
        "migration": {
            "mocks": records(pd.read_csv(migration / "mock_summary.csv")),
            "control": records(pd.read_csv(migration / "control.csv")),
            "detection": read_json(OUTPUTS / "detection_summary.json"),
            "by_type": records(pd.read_csv(OUTPUTS / "detection_by_type.csv")),
        },
        "edi": read_json(OUTPUTS / "edi" / "summary.json"),
        "mrp": read_json(OUTPUTS / "mrp" / "summary.json"),
    }


def governance() -> dict:
    folder = OUTPUTS / "governance"
    assets = pd.read_csv(folder / "data_inventory.csv")
    triage = read_json(OUTPUTS / "triage" / "metrics.json")
    return {
        "scorecard": records(pd.read_csv(folder / "quality_scorecard.csv")),
        "checks": records(pd.read_csv(folder / "quality_checks.csv")),
        "assets": records(assets[["asset", "domain", "owner", "classification", "rows"]]),
        "triage": {key: {k: v for k, v in triage[key].items() if k.endswith("pct") or k == "requests"}
                   for key in ("test", "test_rules_only", "test_model_only")},
    }


def payload() -> dict:
    con = connect(WAREHOUSE_DB, read_only=True)
    data = {"cutover": CUTOVER_DATE, "manufacturing": manufacturing(con), "retail": retail(con)}
    con.close()
    data.update(results())
    data["governance"] = governance()
    data["world"] = json.loads((ASSETS / "world.json").read_text())
    return data


def build() -> dict:
    template = (SOURCES / "template.html").read_text()
    blob = json.dumps(payload(), separators=(",", ":"), allow_nan=False).replace("</", "<\\/")
    page = (template
            .replace("/*STYLE*/", (SOURCES / "style.css").read_text())
            .replace("/*CHARTS*/", (SOURCES / "charts.js").read_text())
            .replace("/*APP*/", (SOURCES / "app.js").read_text())
            .replace("/*DATA*/", blob))  # last, so data is never treated as a marker
    TARGET.write_text(page)
    return {"file": str(TARGET.relative_to(ROOT)), "bytes": TARGET.stat().st_size}


if __name__ == "__main__":
    print(build())
