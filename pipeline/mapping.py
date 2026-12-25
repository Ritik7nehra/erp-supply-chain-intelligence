"""Source-to-target mapping into SAP-style tables.

This one definition drives both the load (``migrate.transform`` builds its SQL
from it) and the mapping document, so the two cannot drift apart.

The tables are a deliberately simplified subset of their SAP namesakes. Field
names follow SAP; this is not a certified SAP load format.

``{s}`` in SQL is the cleansed staging schema being loaded.
"""
from __future__ import annotations

from dataclasses import dataclass

from .config import COMPANY_CODE, CUTOVER_DATE, PLANT, SALES_ORG
from .inject import OPEN_PO, OPEN_SO


@dataclass(frozen=True)
class Field:
    name: str
    expr: str
    sql_type: str
    length: int | None
    mandatory: bool
    source: str
    rule: str


@dataclass(frozen=True)
class Table:
    name: str
    description: str
    source_sql: str
    keys: tuple[str, ...]
    fields: tuple[Field, ...]


def F(name, expr, sql_type="VARCHAR", length=None, mandatory=False, source="", rule="Direct"):
    return Field(name, expr, sql_type, length, mandatory, source, rule)


def matnr(col: str) -> str:
    return f"lpad(CAST({col} AS VARCHAR), 18, '0')"


def doc10(col: str) -> str:
    return f"lpad(CAST({col} AS VARCHAR), 10, '0')"


_MTART = ("CASE WHEN is_made AND is_sellable THEN 'FERT' WHEN is_made THEN 'HALB' "
          "WHEN is_sellable THEN 'HAWA' ELSE 'ROH' END")

_BOM_SOURCE = """
    SELECT b.*, dense_rank() OVER (ORDER BY b.parent_item_id) AS bom_no,
           row_number() OVER (PARTITION BY b.parent_item_id ORDER BY b.component_item_id, b.bom_line_id) AS pos,
           p.base_uom AS parent_uom
    FROM {s}.bom b JOIN {s}.item_master p ON p.item_id = b.parent_item_id
"""

_ROUTING_SOURCE = """
    SELECT r.*, dense_rank() OVER (ORDER BY r.item_id) AS plan_no FROM {s}.routing r
"""

_INFO_SOURCE = """
    SELECT r.*, row_number() OVER (ORDER BY r.item_id, r.vendor_id) AS info_no FROM {s}.info_record r
"""

_PO_LINE_SOURCE = f"""
    SELECT l.*, row_number() OVER (PARTITION BY l.po_id ORDER BY l.po_line_id) AS pos
    FROM {{s}}.po_line l WHERE l.po_id IN (SELECT po_id FROM {{s}}.po_header WHERE {OPEN_PO})
"""

_SO_LINE_SOURCE = f"""
    SELECT l.*, row_number() OVER (PARTITION BY l.so_id ORDER BY l.so_line_id) AS pos
    FROM {{s}}.so_line l WHERE l.so_id IN (SELECT so_id FROM {{s}}.so_header WHERE {OPEN_SO})
"""


def _client() -> Field:
    return F("MANDT", "'100'", length=3, mandatory=True, rule="Constant client 100")


TABLES: tuple[Table, ...] = (
    Table("MARA", "Material master, general data", "SELECT * FROM {s}.item_master", ("MATNR",), (
        _client(),
        F("MATNR", matnr("item_id"), length=18, mandatory=True, source="item_master.item_id",
          rule="Zero-pad to 18"),
        F("BISMT", "item_no", length=18, mandatory=True, source="item_master.item_no", rule="Old material number"),
        F("MTART", _MTART, length=4, mandatory=True, source="item_master.is_made, is_sellable",
          rule="Made+sold=FERT, made=HALB, sold=HAWA, else ROH"),
        F("MBRSH", "'M'", length=1, mandatory=True, rule="Constant: mechanical engineering"),
        F("MATKL", "coalesce('SC' || lpad(CAST(subcategory_id AS VARCHAR), 3, '0'), 'GEN')", length=9,
          mandatory=True, source="item_master.subcategory_id", rule="SC + subcategory, GEN when none"),
        F("MEINS", "base_uom", length=3, mandatory=True, source="item_master.base_uom"),
        F("BRGEW", "weight", "DECIMAL(13,3)", source="item_master.weight"),
        F("GEWEI", "weight_uom", length=3, source="item_master.weight_uom"),
        F("GROES", "nullif(concat_ws(' ', size, size_uom), '')", length=32,
          source="item_master.size, size_uom", rule="Concatenate size and unit"),
        F("ERSDA", "sell_start", "DATE", mandatory=True, source="item_master.sell_start"),
        F("LVORM", f"CASE WHEN sell_end < DATE '{CUTOVER_DATE}' THEN 'X' ELSE '' END", length=1,
          source="item_master.sell_end", rule="Flag for deletion when sales ended before cutover"),
    )),
    Table("MAKT", "Material descriptions", "SELECT * FROM {s}.item_master", ("MATNR", "SPRAS"), (
        _client(),
        F("MATNR", matnr("item_id"), length=18, mandatory=True, source="item_master.item_id"),
        F("SPRAS", "'E'", length=1, mandatory=True, rule="Constant: English"),
        F("MAKTX", "description", length=40, mandatory=True, source="item_master.description"),
    )),
    Table("MARC", "Material master, plant data",
          "SELECT i.*, r.lead_time FROM {s}.item_master i LEFT JOIN (SELECT item_id, min(lead_time_days) AS lead_time "
          "FROM {s}.info_record GROUP BY 1) r USING (item_id)", ("MATNR", "WERKS"), (
        _client(),
        F("MATNR", matnr("item_id"), length=18, mandatory=True, source="item_master.item_id"),
        F("WERKS", f"'{PLANT}'", length=4, mandatory=True, rule="Single plant"),
        F("DISMM", "'VB'", length=2, mandatory=True, rule="Reorder point planning"),
        F("MINBE", "reorder_point", "BIGINT", source="item_master.reorder_point"),
        F("EISBE", "safety_stock", "BIGINT", source="item_master.safety_stock"),
        F("BESKZ", "CASE WHEN is_made THEN 'E' ELSE 'F' END", length=1, mandatory=True,
          source="item_master.is_made", rule="E in-house, F external"),
        F("DZEIT", "days_to_make", "BIGINT", source="item_master.days_to_make"),
        F("PLIFZ", "lead_time", "BIGINT", source="info_record.lead_time_days", rule="Shortest vendor lead time"),
    )),
    Table("MBEW", "Material valuation", "SELECT * FROM {s}.item_master", ("MATNR", "BWKEY"), (
        _client(),
        F("MATNR", matnr("item_id"), length=18, mandatory=True, source="item_master.item_id"),
        F("BWKEY", f"'{PLANT}'", length=4, mandatory=True, rule="Valuation area = plant"),
        F("VPRSV", "'S'", length=1, mandatory=True, rule="Standard price control"),
        F("STPRS", "coalesce(std_cost, 0)", "DECIMAL(19,4)", mandatory=True, source="item_master.std_cost"),
        F("PEINH", "1", "BIGINT", mandatory=True, rule="Price per one unit"),
        F("BKLAS", f"CASE {_MTART} WHEN 'ROH' THEN '3000' WHEN 'HAWA' THEN '3100' WHEN 'HALB' THEN '7900' "
                   "ELSE '7920' END", length=4, mandatory=True, source="derived MTART", rule="Valuation class"),
    )),
    Table("KONP", "Sales list price conditions", "SELECT * FROM {s}.item_master WHERE list_price > 0",
          ("MATNR",), (
        _client(),
        F("KSCHL", "'PR00'", length=4, mandatory=True, rule="Base price condition"),
        F("VKORG", f"'{SALES_ORG}'", length=4, mandatory=True, rule="Single sales organisation"),
        F("MATNR", matnr("item_id"), length=18, mandatory=True, source="item_master.item_id"),
        F("KBETR", "list_price", "DECIMAL(19,4)", mandatory=True, source="item_master.list_price"),
        F("KONWA", "'USD'", length=5, mandatory=True, rule="Constant currency"),
    )),
    Table("MARD", "Storage location stock",
          "SELECT item_id, location_id, sum(qty_on_hand) AS qty FROM {s}.inventory GROUP BY 1, 2",
          ("MATNR", "WERKS", "LGORT"), (
        _client(),
        F("MATNR", matnr("item_id"), length=18, mandatory=True, source="inventory.item_id"),
        F("WERKS", f"'{PLANT}'", length=4, mandatory=True, rule="Single plant"),
        F("LGORT", "'L' || lpad(CAST(location_id AS VARCHAR), 3, '0')", length=4, mandatory=True,
          source="inventory.location_id", rule="L + location"),
        F("LABST", "qty", "DECIMAL(13,3)", mandatory=True, source="inventory.qty_on_hand",
          rule="Sum over shelves and bins"),
    )),
    Table("LFA1", "Vendor master, general", "SELECT * FROM {s}.vendor", ("LIFNR",), (
        _client(),
        F("LIFNR", doc10("vendor_id"), length=10, mandatory=True, source="vendor.vendor_id", rule="Zero-pad to 10"),
        F("NAME1", "substr(name, 1, 35)", length=35, mandatory=True, source="vendor.name", rule="First 35"),
        F("NAME2", "nullif(substr(name, 36, 35), '')", length=35, source="vendor.name", rule="Overflow"),
        F("STRAS", "substr(address_line1, 1, 35)", length=35, source="vendor.address_line1"),
        F("ORT01", "city", length=35, mandatory=True, source="vendor.city"),
        F("PSTLZ", "postal_code", length=10, mandatory=True, source="vendor.postal_code"),
        F("REGIO", "region", length=3, source="vendor.region"),
        F("LAND1", "country", length=3, mandatory=True, source="vendor.country"),
        F("SPERR", "CASE WHEN active THEN '' ELSE 'X' END", length=1, source="vendor.active",
          rule="Block inactive vendors"),
    )),
    Table("LFM1", "Vendor purchasing organisation data", "SELECT * FROM {s}.vendor", ("LIFNR", "EKORG"), (
        _client(),
        F("LIFNR", doc10("vendor_id"), length=10, mandatory=True, source="vendor.vendor_id"),
        F("EKORG", f"'{COMPANY_CODE}'", length=4, mandatory=True, rule="Single purchasing organisation"),
        F("WAERS", "'USD'", length=5, mandatory=True, rule="Constant currency"),
    )),
    Table("EINA", "Purchasing info record, general", _INFO_SOURCE, ("INFNR",), (
        _client(),
        F("INFNR", "lpad(CAST(info_no AS VARCHAR), 10, '0')", length=10, mandatory=True, rule="Generated"),
        F("MATNR", matnr("item_id"), length=18, mandatory=True, source="info_record.item_id"),
        F("LIFNR", doc10("vendor_id"), length=10, mandatory=True, source="info_record.vendor_id"),
    )),
    Table("EINE", "Purchasing info record, organisation data", _INFO_SOURCE, ("INFNR", "EKORG"), (
        _client(),
        F("INFNR", "lpad(CAST(info_no AS VARCHAR), 10, '0')", length=10, mandatory=True, rule="Generated"),
        F("EKORG", f"'{COMPANY_CODE}'", length=4, mandatory=True),
        F("APLFZ", "lead_time_days", "BIGINT", source="info_record.lead_time_days"),
        F("NETPR", "std_price", "DECIMAL(19,4)", mandatory=True, source="info_record.std_price"),
        F("MINBM", "min_qty", "BIGINT", source="info_record.min_qty"),
        F("BPRME", "order_uom", length=3, mandatory=True, source="info_record.order_uom"),
    )),
    Table("KNA1", "Customer master, general", "SELECT * FROM {s}.customer", ("KUNNR",), (
        _client(),
        F("KUNNR", doc10("customer_id"), length=10, mandatory=True, source="customer.customer_id",
          rule="Zero-pad to 10"),
        F("KTOKD", "CASE customer_type WHEN 'STORE' THEN 'ZSTR' ELSE 'ZCON' END", length=4, mandatory=True,
          source="customer.customer_type", rule="Account group"),
        F("NAME1", "substr(name, 1, 35)", length=35, mandatory=True, source="customer.name", rule="First 35"),
        F("NAME2", "nullif(substr(name, 36, 35), '')", length=35, source="customer.name", rule="Overflow"),
        F("STRAS", "substr(address_line1, 1, 35)", length=35, source="customer.address_line1"),
        F("ORT01", "city", length=35, source="customer.city"),
        F("PSTLZ", "postal_code", length=10, source="customer.postal_code"),
        F("REGIO", "region", length=3, source="customer.region"),
        F("LAND1", "country", length=3, mandatory=True, source="customer.country"),
    )),
    Table("MAST", "Material to BOM link",
          "SELECT DISTINCT parent_item_id, bom_no FROM (" + _BOM_SOURCE + ")", ("MATNR", "STLNR"), (
        _client(),
        F("MATNR", matnr("parent_item_id"), length=18, mandatory=True, source="bom.parent_item_id"),
        F("WERKS", f"'{PLANT}'", length=4, mandatory=True),
        F("STLAN", "'1'", length=1, mandatory=True, rule="Production BOM"),
        F("STLNR", "lpad(CAST(bom_no AS VARCHAR), 8, '0')", length=8, mandatory=True, rule="Generated"),
        F("STLAL", "'01'", length=2, mandatory=True, rule="Single alternative"),
    )),
    Table("STKO", "BOM header",
          "SELECT bom_no, any_value(parent_uom) AS parent_uom, min(valid_from) AS valid_from FROM ("
          + _BOM_SOURCE + ") GROUP BY bom_no", ("STLNR",), (
        _client(),
        F("STLNR", "lpad(CAST(bom_no AS VARCHAR), 8, '0')", length=8, mandatory=True, rule="Generated"),
        F("STLAL", "'01'", length=2, mandatory=True),
        F("BMENG", "1", "DECIMAL(13,3)", mandatory=True, rule="Quantities are per one unit"),
        F("BMEIN", "parent_uom", length=3, mandatory=True, source="item_master.base_uom (parent)"),
        F("DATUV", "valid_from", "DATE", mandatory=True, source="bom.valid_from", rule="Earliest line"),
    )),
    Table("STPO", "BOM items", _BOM_SOURCE, ("STLNR", "STLKN"), (
        _client(),
        F("STLNR", "lpad(CAST(bom_no AS VARCHAR), 8, '0')", length=8, mandatory=True, rule="Generated"),
        F("STLKN", "lpad(CAST(bom_line_id AS VARCHAR), 8, '0')", length=8, mandatory=True,
          source="bom.bom_line_id"),
        F("POSNR", "lpad(CAST(pos * 10 AS VARCHAR), 4, '0')", length=4, mandatory=True, rule="10, 20, 30"),
        F("POSTP", "'L'", length=1, mandatory=True, rule="Stock item"),
        F("IDNRK", matnr("component_item_id"), length=18, mandatory=True, source="bom.component_item_id"),
        F("MENGE", "qty", "DECIMAL(13,3)", mandatory=True, source="bom.qty"),
        F("MEINS", "uom", length=3, mandatory=True, source="bom.uom"),
        F("DATUV", "valid_from", "DATE", mandatory=True, source="bom.valid_from"),
        F("DATUB", "coalesce(valid_to, DATE '9999-12-31')", "DATE", mandatory=True, source="bom.valid_to",
          rule="Open end = 9999-12-31"),
    )),
    Table("CRHD", "Work centres", "SELECT * FROM {s}.location", ("ARBPL",), (
        _client(),
        F("ARBPL", "'WC' || lpad(CAST(location_id AS VARCHAR), 3, '0')", length=8, mandatory=True,
          source="location.location_id", rule="WC + location"),
        F("WERKS", f"'{PLANT}'", length=4, mandatory=True),
        F("KTEXT", "substr(name, 1, 40)", length=40, mandatory=True, source="location.name"),
    )),
    Table("MAPL", "Material to routing link", "SELECT DISTINCT item_id, plan_no FROM (" + _ROUTING_SOURCE + ")",
          ("MATNR", "PLNNR"), (
        _client(),
        F("MATNR", matnr("item_id"), length=18, mandatory=True, source="routing.item_id"),
        F("WERKS", f"'{PLANT}'", length=4, mandatory=True),
        F("PLNNR", "lpad(CAST(plan_no AS VARCHAR), 8, '0')", length=8, mandatory=True, rule="Generated"),
    )),
    Table("PLKO", "Routing header", "SELECT DISTINCT plan_no FROM (" + _ROUTING_SOURCE + ")", ("PLNNR",), (
        _client(),
        F("PLNTY", "'N'", length=1, mandatory=True, rule="Routing"),
        F("PLNNR", "lpad(CAST(plan_no AS VARCHAR), 8, '0')", length=8, mandatory=True, rule="Generated"),
        F("VERWE", "'1'", length=3, mandatory=True, rule="Production"),
        F("STATU", "'4'", length=3, mandatory=True, rule="Released"),
    )),
    Table("PLPO", "Routing operations", _ROUTING_SOURCE, ("PLNNR", "VORNR"), (
        _client(),
        F("PLNNR", "lpad(CAST(plan_no AS VARCHAR), 8, '0')", length=8, mandatory=True, rule="Generated"),
        F("VORNR", "lpad(CAST(op_seq * 10 AS VARCHAR), 4, '0')", length=4, mandatory=True,
          source="routing.op_seq"),
        F("ARBPL", "'WC' || lpad(CAST(location_id AS VARCHAR), 3, '0')", length=8, mandatory=True,
          source="routing.location_id"),
        F("VGW01", "std_hours", "DECIMAL(9,3)", mandatory=True, source="routing.std_hours",
          rule="Median actual hours"),
    )),
    Table("EKKO", "Open purchase order headers", f"SELECT * FROM {{s}}.po_header WHERE {OPEN_PO}", ("EBELN",), (
        _client(),
        F("EBELN", doc10("po_id"), length=10, mandatory=True, source="po_header.po_id"),
        F("BSART", "'NB'", length=4, mandatory=True, rule="Standard order"),
        F("LIFNR", doc10("vendor_id"), length=10, mandatory=True, source="po_header.vendor_id"),
        F("EKORG", f"'{COMPANY_CODE}'", length=4, mandatory=True),
        F("BEDAT", "order_date", "DATE", mandatory=True, source="po_header.order_date"),
    )),
    Table("EKPO", "Open purchase order items", _PO_LINE_SOURCE, ("EBELN", "EBELP"), (
        _client(),
        F("EBELN", doc10("po_id"), length=10, mandatory=True, source="po_line.po_id"),
        F("EBELP", "lpad(CAST(pos * 10 AS VARCHAR), 5, '0')", length=5, mandatory=True, rule="10, 20, 30"),
        F("MATNR", matnr("item_id"), length=18, mandatory=True, source="po_line.item_id"),
        F("MENGE", "qty", "DECIMAL(13,3)", mandatory=True, source="po_line.qty"),
        F("NETPR", "unit_price", "DECIMAL(19,4)", mandatory=True, source="po_line.unit_price"),
        F("NETWR", "line_total", "DECIMAL(19,4)", mandatory=True, source="po_line.line_total"),
        F("EINDT", "due_date", "DATE", mandatory=True, source="po_line.due_date", rule="Delivery date"),
    )),
    Table("VBAK", "Open sales order headers", f"SELECT * FROM {{s}}.so_header WHERE {OPEN_SO}", ("VBELN",), (
        _client(),
        F("VBELN", doc10("so_id"), length=10, mandatory=True, source="so_header.so_id"),
        F("AUART", "'OR'", length=4, mandatory=True, rule="Standard order"),
        F("VKORG", f"'{SALES_ORG}'", length=4, mandatory=True),
        F("KUNNR", doc10("customer_id"), length=10, mandatory=True, source="so_header.customer_id"),
        F("ERDAT", "order_date", "DATE", mandatory=True, source="so_header.order_date"),
        F("VDATU", "due_date", "DATE", mandatory=True, source="so_header.due_date",
          rule="Requested delivery date"),
    )),
    Table("VBAP", "Open sales order items", _SO_LINE_SOURCE, ("VBELN", "POSNR"), (
        _client(),
        F("VBELN", doc10("so_id"), length=10, mandatory=True, source="so_line.so_id"),
        F("POSNR", "lpad(CAST(pos * 10 AS VARCHAR), 6, '0')", length=6, mandatory=True, rule="10, 20, 30"),
        F("MATNR", matnr("item_id"), length=18, mandatory=True, source="so_line.item_id"),
        F("KWMENG", "qty", "DECIMAL(15,3)", mandatory=True, source="so_line.qty"),
        F("NETPR", "unit_price * (1 - discount)", "DECIMAL(19,4)", mandatory=True,
          source="so_line.unit_price, discount", rule="Price after discount"),
        F("NETWR", "line_total", "DECIMAL(19,4)", mandatory=True, source="so_line.line_total"),
    )),
)

BY_NAME = {t.name: t for t in TABLES}


def select_sql(table: Table, schema: str) -> str:
    cols = ",\n  ".join(f"CAST({f.expr} AS {f.sql_type}) AS {f.name}" for f in table.fields)
    return f"SELECT\n  {cols}\nFROM ({table.source_sql.format(s=schema)}) AS src"
