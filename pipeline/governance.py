"""Data inventory and quality scorecard, read from the databases themselves.

What exists, how big it is, which columns hold personal data and what feeds
what are all looked up, so the inventory cannot drift from the pipeline. Only
ownership, classification policy and retention are written down here.
"""
from __future__ import annotations

import re

import pandas as pd

from . import mapping
from .config import DOCS, LEGACY_DB, OUTPUTS, ROOT, TARGET_DB, WAREHOUSE_DB, connect, scalar

FOLDER = OUTPUTS / "governance"
DOCUMENT = DOCS / "07_governance" / "data_inventory.md"

# table (lower case) -> business domain
DOMAINS = {
    "Materials": ["item_master", "mara", "makt", "marc", "mbew", "hist_item_master", "dim_material", "stg_material",
                  "hist_product_cost", "stg_product_cost", "stg_item_category"],
    "Pricing": ["konp"],
    "Bills of materials": ["bom", "mast", "stko", "stpo", "stg_bom_item", "bom_exploded"],
    "Stock": ["inventory", "mard", "fct_inventory", "mart_inventory_health", "stg_stock"],
    "Locations and work centres": ["location", "crhd", "hist_location", "stg_storage_location"],
    "Routings": ["routing", "mapl", "plko", "plpo"],
    "Vendors": ["vendor", "lfa1", "lfm1", "hist_vendor", "dim_vendor", "mart_vendor_scorecard",
                "stg_vendor", "stg_vendor_history"],
    "Purchasing": ["info_record", "po_header", "po_line", "eina", "eine", "ekko", "ekpo", "hist_po_header",
                   "hist_po_line", "stg_purchase_line", "fct_purchase_order_line"],
    "Customers": ["customer", "kna1", "hist_customer", "dim_customer", "stg_customer", "stg_customer_history"],
    "Sales": ["so_header", "so_line", "vbak", "vbap", "hist_so_header", "hist_so_line", "stg_sales_line",
              "fct_sales_order_line", "mart_monthly_sales"],
    "Production": ["hist_work_order", "fct_work_order", "stg_work_order"],
    "Reference": ["uom", "ref_territory", "stg_territory", "dim_date"],
    "Retail": ["calendar", "sell_prices", "sales_wide", "sales_holdout_wide", "m5_weights", "stg_calendar",
               "stg_sell_price", "dim_calendar", "dim_item", "dim_store", "fct_daily_sales",
               "fct_weekly_sales_price", "mart_store_month", "stg_sales_history", "stg_sales_arriving",
               "stg_sales_series"],
}
OWNERS = {
    "Materials": "Materials data steward", "Pricing": "Commercial lead", "Bills of materials": "Engineering lead",
    "Stock": "Warehouse lead", "Locations and work centres": "Warehouse lead", "Routings": "Engineering lead",
    "Vendors": "Procurement lead", "Purchasing": "Procurement lead", "Customers": "Commercial lead",
    "Sales": "Commercial lead", "Production": "Engineering lead", "Reference": "Data lead", "Retail": "Commercial lead",
}
CLASSIFICATION = {
    "Locations and work centres": "Internal", "Reference": "Internal", "Retail": "Public",
}
# Columns that identify a person when the row is about an individual.
IDENTIFIERS = {"name", "name1", "name2", "address_line1", "stras", "postal_code", "pstlz", "account_no"}
# How each table says that a row is an individual.
INDIVIDUAL = {"customer": "customer_type = 'PERSON'", "hist_customer": "customer_type = 'PERSON'",
              "kna1": "KTOKD = 'ZCON'", "sap_kna1": "KTOKD = 'ZCON'", "dim_customer": "customer_type = 'Individual'",
              "stg_customer": "customer_type = 'Individual'"}
LAYERS = {
    ("legacy", "erp"): ("1 Legacy extract", "Delete 90 days after go-live", "One-off per mock load"),
    ("target", "mock3"): ("2 SAP-style load", "Delete 90 days after go-live", "One-off per mock load"),
    ("warehouse", "raw_mfg"): ("3 Warehouse raw", "7 years", "Daily"),
    ("warehouse", "raw_retail"): ("3 Warehouse raw", "While the data licence allows", "Daily"),
    ("warehouse", "mfg_staging"): ("4 Warehouse staging", "Rebuilt each run", "Daily"),
    ("warehouse", "mfg_marts"): ("5 Warehouse marts", "Rebuilt each run", "Daily"),
    ("warehouse", "retail_staging"): ("4 Warehouse staging", "Rebuilt each run", "Daily"),
    ("warehouse", "retail_marts"): ("5 Warehouse marts", "Rebuilt each run", "Daily"),
}
FILES = [
    ("outputs/edi/850", "Purchasing", "EDI purchase orders", "warehouse.raw_mfg.sap_ekko and history"),
    ("outputs/edi/856", "Purchasing", "EDI ship notices", "receipts in the purchase history"),
    ("outputs/edi/810", "Purchasing", "EDI invoices", "receipts in the purchase history"),
    ("outputs/load_files/mock3", "Customers", "ERP load files, including customer names", "target.mock3"),
    ("dashboards/powerbi/data", "Sales", "Star-schema extracts for BI tools, names masked", "warehouse marts"),
    ("dashboards/supply_chain_dashboard.html", "Sales", "Dashboard with city-level totals", "warehouse marts, outputs"),
    ("outputs/error_ledger.csv", "Reference", "Record of injected errors (hidden from rules)", "legacy.truth.ledger"),
]


def domain_of(table: str) -> str:
    name = table.lower().removeprefix("sap_")
    for domain, tables in DOMAINS.items():
        if name in tables or table.lower() in tables:
            return domain
    raise KeyError(f"No domain is recorded for table {table}; add it to DOMAINS")


def model_parents() -> dict[str, list[str]]:
    parents = {}
    for path in sorted((ROOT / "dbt" / "models").rglob("*.sql")):
        sql = path.read_text()
        found = re.findall(r"ref\(\s*'(\w+)'\s*\)", sql)
        # unpivot_days() reads the source it is given.
        found += [f"{a}.{b}" for a, b in re.findall(r"(?:source|unpivot_days)\(\s*'(\w+)'\s*,\s*'(\w+)'", sql)]
        parents[path.stem] = sorted(set(found))
    return parents


def upstream(database: str, schema: str, table: str, models: dict[str, list[str]]) -> str:
    if database == "legacy":
        return "AdventureWorks extract (schema aw)"
    if database == "target":
        source = next(t for t in mapping.TABLES if t.name == table)
        return ", ".join(sorted({f"legacy.erp.{n}" for n in re.findall(r"\{s\}\.(\w+)", source.source_sql)}))
    if schema == "raw_retail":
        return "M5 CSV files"
    if schema == "raw_mfg":
        if table.startswith("sap_"):
            return f"target.mock3.{table[4:].upper()}"
        if table in ("hist_work_order", "hist_product_cost", "ref_territory"):
            return "AdventureWorks extract (schema aw)"
        return f"target.stage3.{table[5:]} (steward-corrected)"
    return ", ".join(models.get(table, []))


def inventory() -> pd.DataFrame:
    models = model_parents()
    paths = {"legacy": LEGACY_DB, "target": TARGET_DB, "warehouse": WAREHOUSE_DB}
    rows = []
    for database, path in paths.items():
        con = connect(path, read_only=True)
        tables = con.execute("SELECT table_schema, table_name FROM information_schema.tables ORDER BY 1, 2").fetchall()
        for schema, table in tables:
            if (database, schema) not in LAYERS:
                continue  # working copies: dirty data, earlier mock loads, the truth ledger
            layer, retention, refresh = LAYERS[(database, schema)]
            domain = domain_of(table)
            names = [r[0] for r in con.execute(
                "SELECT column_name FROM information_schema.columns WHERE table_schema = ? AND table_name = ? "
                "ORDER BY ordinal_position", [schema, table]).fetchall()]
            qualified = f'"{schema}"."{table}"'
            identifiers, people = [], 0
            individual = INDIVIDUAL.get(table.lower())
            if individual:
                for column in names:
                    if column.lower() in IDENTIFIERS:
                        filled = scalar(con, f'SELECT count("{column}") FROM {qualified} WHERE {individual}')
                        if filled:
                            identifiers.append(column)
                            people = max(people, filled)
            classification = "Restricted" if identifiers else CLASSIFICATION.get(domain, "Confidential")
            rows.append({
                "asset": f"{database}.{schema}.{table}", "layer": layer, "domain": domain,
                "owner": OWNERS[domain], "classification": classification,
                "personal_data": ", ".join(identifiers) if identifiers else "none found",
                "individuals_identified": people,
                "rows": scalar(con, f"SELECT count(*) FROM {qualified}"), "columns": len(names),
                "upstream": upstream(database, schema, table, models), "refresh": refresh, "retention": retention,
            })
        con.close()
    for location, domain, description, source in FILES:
        path = ROOT / location
        # "rows" of a folder is its file count. Only the extracts count in the BI folder: a workbook
        # made by hand to upload them would otherwise change the published figure.
        pattern = "*.csv" if location == "dashboards/powerbi/data" else "*"
        count = len(list(path.glob(pattern))) if path.is_dir() else None
        restricted = location.startswith("outputs/load_files")
        rows.append({
            "asset": location, "layer": "6 Files", "domain": domain, "owner": OWNERS[domain],
            "classification": "Restricted" if restricted else "Confidential",
            "personal_data": "NAME1, NAME2, STRAS, PSTLZ (KNA1 load file)" if restricted else "none",
            "individuals_identified": None, "rows": count, "columns": None,
            "upstream": source, "refresh": "Each run", "retention": "Rebuilt each run", "description": description,
        })
    frame = pd.DataFrame(rows)
    # Counts stay whole numbers even though some assets have none.
    return frame.astype(dict.fromkeys(("individuals_identified", "rows", "columns"), "Int64"))


def rule_scorecard() -> pd.DataFrame:
    """The migration rules, before cleansing (mock 1) and after stewardship (mock 3)."""
    rules = pd.read_csv(OUTPUTS / "migration" / "scorecard.csv")
    domain = {"item_master": "Materials", "bom": "Bills of materials", "inventory": "Stock", "vendor": "Vendors",
              "info_record": "Purchasing", "po_header": "Purchasing", "po_line": "Purchasing",
              "so_header": "Sales", "so_line": "Sales", "customer": "Customers", "routing": "Routings"}
    rules = rules[rules.mock.isin([1, rules.mock.max()])].copy()
    rules["domain"] = rules.table_name.map(domain)
    rules["stage"] = rules.mock.map({1: "as extracted", rules.mock.max(): "after cleansing and stewardship"})
    return rules.rename(columns={"rule": "check"})[["domain", "dimension", "check", "stage", "records", "failed"]]


RETAIL_CHECKS = [
    ("Retail", "completeness", "Days with sales have a shelf price for that store, item and week",
     """SELECT count(*), count(*) FILTER (WHERE p.sell_price IS NULL)
        FROM retail_marts.fct_daily_sales s JOIN retail_marts.dim_calendar c USING (day_index)
        LEFT JOIN retail_staging.stg_sell_price p
          ON p.store_id = s.store_id AND p.item_id = s.item_id AND p.wm_yr_wk = c.wm_yr_wk
        WHERE s.units > 0"""),
    ("Retail", "uniqueness", "One price per store, item and week",
     """SELECT count(*), count(*) - count(DISTINCT (store_id, item_id, wm_yr_wk))
        FROM retail_staging.stg_sell_price"""),
    ("Retail", "validity", "Shelf prices are above zero",
     "SELECT count(*), count(*) FILTER (WHERE sell_price <= 0) FROM retail_staging.stg_sell_price"),
    ("Retail", "completeness", "The calendar has every day in its range",
     """SELECT date_diff('day', min(date), max(date)) + 1,
               date_diff('day', min(date), max(date)) + 1 - count(DISTINCT date)
        FROM retail_marts.dim_calendar"""),
    ("Customers", "completeness", "Customer has a usable map location",
     "SELECT count(*), count(*) FILTER (WHERE latitude IS NULL) FROM mfg_marts.dim_customer"),
    ("Vendors", "completeness", "Vendor has a usable map location",
     "SELECT count(*), count(*) FILTER (WHERE latitude IS NULL) FROM mfg_marts.dim_vendor"),
]


def scorecard() -> pd.DataFrame:
    con = connect(WAREHOUSE_DB, read_only=True)
    extra = []
    for domain, dimension, check, sql in RETAIL_CHECKS:
        records, failed = con.execute(sql).fetchall()[0]
        extra.append({"domain": domain, "dimension": dimension, "check": check, "stage": "current",
                      "records": records, "failed": failed})
    con.close()
    table = pd.concat([rule_scorecard(), pd.DataFrame(extra)], ignore_index=True)
    table["pass_pct"] = (100 * (1 - table.failed / table.records.where(table.records > 0))).round(3)
    return table


def summarise(checks: pd.DataFrame) -> pd.DataFrame:
    """Per domain and stage: the average check, and the weakest one.

    Checks are averaged rather than pooling rows, so that a table with 120,000
    clean order lines cannot hide a failing check on 500 materials.
    """
    grouped = checks.groupby(["domain", "stage"], sort=True)
    out = grouped.agg(checks=("check", "size"), score_pct=("pass_pct", "mean"),
                      weakest_pct=("pass_pct", "min"), records_failed=("failed", "sum")).reset_index()
    weakest = checks.loc[grouped.pass_pct.idxmin(), ["domain", "stage", "check"]]
    out = out.merge(weakest.rename(columns={"check": "weakest_check"}), on=["domain", "stage"])
    out[["score_pct", "weakest_pct"]] = out[["score_pct", "weakest_pct"]].round(2)
    return out


def markdown(assets: pd.DataFrame, summary: pd.DataFrame) -> str:
    def table(frame: pd.DataFrame) -> str:
        head = "| " + " | ".join(frame.columns) + " |\n|" + "---|" * len(frame.columns) + "\n"
        body = "".join("| " + " | ".join("" if pd.isna(v) else str(v) for v in row) + " |\n"
                       for row in frame.itertuples(index=False))
        return head + body

    by_class = assets.groupby(["classification", "layer"]).size().unstack(fill_value=0).reset_index()
    restricted = assets[assets.classification == "Restricted"][["asset", "owner", "personal_data", "retention"]]
    short = assets[["asset", "domain", "owner", "classification", "rows", "upstream"]].copy()
    return (
        "# Data inventory and quality scorecard\n\n"
        "Generated by `python -m pipeline.governance`. Do not edit by hand. "
        "Full detail: `outputs/governance/`.\n\n"
        f"## Assets by classification and layer\n\n{table(by_class)}\n"
        f"## Restricted assets (identify individuals)\n\n{table(restricted)}\n"
        "Personal identifiers stop before the warehouse: no warehouse table is Restricted.\n\n"
        f"## Quality scorecard\n\n{table(summary)}\n"
        "The score is the average pass rate of a domain's checks; the weakest check is shown beside it.\n\n"
        f"## Inventory\n\n{table(short)}"
    )


def run() -> dict:
    FOLDER.mkdir(parents=True, exist_ok=True)
    DOCUMENT.parent.mkdir(parents=True, exist_ok=True)
    assets = inventory()
    checks = scorecard()
    summary = summarise(checks)
    assets.to_csv(FOLDER / "data_inventory.csv", index=False)
    checks.to_csv(FOLDER / "quality_checks.csv", index=False)
    summary.to_csv(FOLDER / "quality_scorecard.csv", index=False)
    DOCUMENT.write_text(markdown(assets, summary))
    leaked = assets[(assets.classification == "Restricted") & assets.asset.str.startswith("warehouse.")]
    if len(leaked):
        raise SystemExit(f"Personal identifiers reached the warehouse: {', '.join(leaked.asset)}")
    return {"assets": len(assets), "restricted": int((assets.classification == "Restricted").sum()),
            "checks": len(checks)}


if __name__ == "__main__":
    result = run()
    print(result)
    print(pd.read_csv(FOLDER / "quality_scorecard.csv").to_string(index=False))
