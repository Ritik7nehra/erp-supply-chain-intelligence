"""Shape AdventureWorks into the flat extract files an old ERP would hand over.

The result (schema ``erp`` in legacy.duckdb) is the clean "truth". ``inject.py`` copies it and
damages the copy; the migration only ever reads the damaged copy.
"""
from __future__ import annotations

from .config import LEGACY_DB, connect, scalar

# Primary key of every legacy table. Used to identify records consistently in
# the error ledger and in data quality findings.
KEYS: dict[str, tuple[str, ...]] = {
    "item_master": ("item_id",),
    "bom": ("bom_line_id",),
    "inventory": ("item_id", "location_id", "shelf", "bin"),
    "location": ("location_id",),
    "uom": ("code",),
    "vendor": ("vendor_id",),
    "info_record": ("item_id", "vendor_id"),
    "customer": ("customer_id",),
    "routing": ("item_id", "op_seq"),
    "po_header": ("po_id",),
    "po_line": ("po_line_id",),
    "so_header": ("so_id",),
    "so_line": ("so_line_id",),
}

_SQL: dict[str, str] = {
    "uom": """
        SELECT trim(UnitMeasureCode) AS code, Name AS name FROM aw."UnitMeasure"
    """,
    "item_master": """
        WITH comp_uom AS (
            SELECT ComponentID AS item_id, mode(trim(UnitMeasureCode)) AS uom
            FROM aw."BillOfMaterials" WHERE ProductAssemblyID IS NOT NULL GROUP BY 1
        )
        SELECT p.ProductID AS item_id,
               p.ProductNumber AS item_no,
               p.Name AS description,
               coalesce(c.uom, 'EA') AS base_uom,
               p.MakeFlag AS is_made,
               p.FinishedGoodsFlag AS is_sellable,
               s.Name AS subcategory,
               s.ProductSubcategoryID AS subcategory_id,
               cat.Name AS category,
               p.StandardCost AS std_cost,
               p.ListPrice AS list_price,
               p.Weight AS weight,
               trim(p.WeightUnitMeasureCode) AS weight_uom,
               p.Size AS size,
               trim(p.SizeUnitMeasureCode) AS size_uom,
               p.SafetyStockLevel AS safety_stock,
               p.ReorderPoint AS reorder_point,
               p.DaysToManufacture AS days_to_make,
               CAST(p.SellStartDate AS DATE) AS sell_start,
               CAST(p.SellEndDate AS DATE) AS sell_end,
               p.Color AS color
        FROM aw."Product" p
        LEFT JOIN comp_uom c ON c.item_id = p.ProductID
        LEFT JOIN aw."ProductSubcategory" s USING (ProductSubcategoryID)
        LEFT JOIN aw."ProductCategory" cat ON cat.ProductCategoryID = s.ProductCategoryID
    """,
    # Rows without a parent only mark a finished product as a BOM root; they are
    # not parent-component relationships and are not migrated as BOM items.
    "bom": """
        SELECT BillOfMaterialsID AS bom_line_id,
               ProductAssemblyID AS parent_item_id,
               ComponentID AS component_item_id,
               PerAssemblyQty AS qty,
               trim(UnitMeasureCode) AS uom,
               CAST(StartDate AS DATE) AS valid_from,
               CAST(EndDate AS DATE) AS valid_to
        FROM aw."BillOfMaterials" WHERE ProductAssemblyID IS NOT NULL
    """,
    "location": """
        SELECT LocationID AS location_id, Name AS name, CostRate AS cost_rate,
               Availability AS availability
        FROM aw."Location"
    """,
    "inventory": """
        SELECT ProductID AS item_id, LocationID AS location_id, trim(Shelf) AS shelf,
               Bin AS bin, Quantity AS qty_on_hand
        FROM aw."ProductInventory"
    """,
    "vendor": """
        SELECT v.BusinessEntityID AS vendor_id, v.AccountNumber AS account_no, v.Name AS name,
               v.CreditRating AS credit_rating, v.PreferredVendorStatus AS preferred,
               v.ActiveFlag AS active, a.AddressLine1 AS address_line1, a.City AS city,
               trim(sp.StateProvinceCode) AS region, a.PostalCode AS postal_code,
               trim(sp.CountryRegionCode) AS country, g.latitude, g.longitude
        FROM aw."Vendor" v
        LEFT JOIN (
            SELECT BusinessEntityID, min(AddressID) AS AddressID
            FROM aw."BusinessEntityAddress" GROUP BY 1
        ) b USING (BusinessEntityID)
        LEFT JOIN aw."Address" a USING (AddressID)
        LEFT JOIN aw."StateProvince" sp USING (StateProvinceID)
        LEFT JOIN aw."AddressGeo" g ON g.AddressID = a.AddressID
    """,
    "info_record": """
        SELECT ProductID AS item_id, BusinessEntityID AS vendor_id,
               AverageLeadTime AS lead_time_days, StandardPrice AS std_price,
               LastReceiptCost AS last_receipt_cost, MinOrderQty AS min_qty,
               MaxOrderQty AS max_qty, trim(UnitMeasureCode) AS order_uom
        FROM aw."ProductVendor"
    """,
    "customer": """
        WITH pick AS (
            -- one address per business entity: Home/Main Office before Shipping
            SELECT BusinessEntityID, arg_min(AddressID, CASE t.Name
                       WHEN 'Main Office' THEN 1 WHEN 'Home' THEN 2 ELSE 3 END * 1000000 + AddressID) AS AddressID
            FROM aw."BusinessEntityAddress" b JOIN aw."AddressType" t USING (AddressTypeID)
            GROUP BY 1
        )
        SELECT c.CustomerID AS customer_id, c.AccountNumber AS account_no,
               CASE WHEN c.StoreID IS NOT NULL THEN 'STORE' ELSE 'PERSON' END AS customer_type,
               coalesce(s.Name, concat_ws(' ', p.FirstName, p.LastName)) AS name,
               st.Name AS territory, a.AddressLine1 AS address_line1, a.City AS city,
               trim(sp.StateProvinceCode) AS region, a.PostalCode AS postal_code,
               trim(sp.CountryRegionCode) AS country, g.latitude, g.longitude
        FROM aw."Customer" c
        LEFT JOIN aw."Store" s ON s.BusinessEntityID = c.StoreID
        LEFT JOIN aw."Person" p ON p.BusinessEntityID = c.PersonID
        LEFT JOIN aw."SalesTerritory" st ON st.TerritoryID = c.TerritoryID
        LEFT JOIN pick ON pick.BusinessEntityID = coalesce(c.StoreID, c.PersonID)
        LEFT JOIN aw."Address" a ON a.AddressID = pick.AddressID
        LEFT JOIN aw."StateProvince" sp ON sp.StateProvinceID = a.StateProvinceID
        LEFT JOIN aw."AddressGeo" g ON g.AddressID = a.AddressID
    """,
    # AdventureWorks records routings per work order. Every product uses one
    # operation sequence, so the standard routing is that sequence with the
    # median resource hours.
    "routing": """
        SELECT ProductID AS item_id, OperationSequence AS op_seq, LocationID AS location_id,
               CAST(median(ActualResourceHrs) AS DECIMAL(9,4)) AS std_hours
        FROM aw."WorkOrderRouting"
        GROUP BY 1, 2, 3
    """,
    "po_header": """
        SELECT PurchaseOrderID AS po_id, VendorID AS vendor_id, CAST(OrderDate AS DATE) AS order_date,
               CAST(ShipDate AS DATE) AS ship_date, Status AS status, SubTotal AS subtotal,
               TaxAmt AS tax, Freight AS freight
        FROM aw."PurchaseOrderHeader"
    """,
    "po_line": """
        SELECT PurchaseOrderDetailID AS po_line_id, PurchaseOrderID AS po_id, ProductID AS item_id,
               OrderQty AS qty, UnitPrice AS unit_price,
               CAST(LineTotal AS DECIMAL(19,4)) AS line_total, CAST(DueDate AS DATE) AS due_date,
               ReceivedQty AS received_qty, RejectedQty AS rejected_qty
        FROM aw."PurchaseOrderDetail"
    """,
    "so_header": """
        SELECT SalesOrderID AS so_id, CustomerID AS customer_id, CAST(OrderDate AS DATE) AS order_date,
               CAST(DueDate AS DATE) AS due_date, CAST(ShipDate AS DATE) AS ship_date, Status AS status,
               OnlineOrderFlag AS is_online, TerritoryID AS territory_id, SubTotal AS subtotal,
               TaxAmt AS tax, Freight AS freight
        FROM aw."SalesOrderHeader"
    """,
    "so_line": """
        SELECT SalesOrderDetailID AS so_line_id, SalesOrderID AS so_id, ProductID AS item_id,
               OrderQty AS qty, UnitPrice AS unit_price, UnitPriceDiscount AS discount,
               CAST(LineTotal AS DECIMAL(19,4)) AS line_total
        FROM aw."SalesOrderDetail"
    """,
}


def build() -> dict[str, int]:
    con = connect(LEGACY_DB)
    con.execute("CREATE SCHEMA IF NOT EXISTS erp")
    counts = {}
    for table, sql in _SQL.items():
        order = ", ".join(KEYS[table])
        con.execute(f"CREATE OR REPLACE TABLE erp.{table} AS SELECT * FROM ({sql}) ORDER BY {order}")
        counts[table] = scalar(con, f"SELECT count(*) FROM erp.{table}")
        dupes = scalar(con, f"SELECT count(*) FROM (SELECT {order} FROM erp.{table} GROUP BY ALL HAVING count(*) > 1)")
        if dupes:
            raise ValueError(f"erp.{table}: key {KEYS[table]} is not unique in the clean source")
    con.close()
    return counts


if __name__ == "__main__":
    for name, count in build().items():
        print(f"  {name:14s}{count:>10,}")
