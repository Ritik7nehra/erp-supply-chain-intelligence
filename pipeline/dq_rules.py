"""Data quality rules for the legacy extract.

These are business rules. They know nothing about the error injector or its
ledger. Each rule returns the keys of the records that break it, in the key
order given by ``legacy.KEYS`` for its table.

``{s}`` in a query is replaced by the schema being checked.
"""
from __future__ import annotations

from dataclasses import dataclass

# Normalisers used to spot records that differ only in formatting.
NORM = "regexp_replace(upper(coalesce({c}, '')), '[^A-Z0-9]', '', 'g')"
NORM_VENDOR = (
    "regexp_replace(regexp_replace(upper(coalesce({c}, '')), "
    "'\\b(INCORPORATED|INC|CORPORATION|CORP|COMPANY|CO|LIMITED|LTD|LLC)\\b', '', 'g'), "
    "'[^A-Z0-9]', '', 'g')"
)


@dataclass(frozen=True)
class Rule:
    id: str
    table: str
    name: str
    dimension: str          # completeness, uniqueness, validity, consistency, integrity
    severity: str           # "reject": record cannot load. "warn": load and review.
    fields: tuple[str, ...]  # fields the rule examines ("record" = whole record)
    sql: str | None         # None for rules implemented in Python (see dq.py)


def _duplicates(table: str, key: str, expr: str) -> str:
    """Every record after the first (lowest key) that shares the same value."""
    return (f"SELECT {key} FROM (SELECT {key}, {expr} AS v, row_number() OVER "
            f"(PARTITION BY {expr} ORDER BY {key}) AS n FROM {{s}}.{table}) "
            f"WHERE n > 1 AND v <> ''")


RULES: list[Rule] = [
    # ---- material master ----
    Rule("DQ-001", "item_master", "Item number is unique", "uniqueness", "reject", ("record",),
         _duplicates("item_master", "item_id", NORM.format(c="item_no"))),
    Rule("DQ-002", "item_master", "Item description is unique", "uniqueness", "reject", ("record",),
         _duplicates("item_master", "item_id", NORM.format(c="description"))),
    Rule("DQ-003", "item_master", "Base unit of measure is filled", "completeness", "reject", ("base_uom",),
         "SELECT item_id FROM {s}.item_master WHERE coalesce(trim(base_uom), '') = ''"),
    Rule("DQ-004", "item_master", "Base unit of measure exists", "validity", "reject", ("base_uom",),
         "SELECT item_id FROM {s}.item_master WHERE trim(base_uom) <> '' "
         "AND base_uom NOT IN (SELECT code FROM {s}.uom)"),
    Rule("DQ-005", "item_master", "Description is filled", "completeness", "reject", ("description",),
         "SELECT item_id FROM {s}.item_master WHERE coalesce(trim(description), '') = ''"),
    Rule("DQ-006", "item_master", "Standard cost is not negative", "validity", "reject", ("std_cost",),
         "SELECT item_id FROM {s}.item_master WHERE std_cost < 0"),
    Rule("DQ-007", "item_master", "Sellable items are priced at or above cost", "consistency", "warn",
         ("std_cost", "list_price"),
         "SELECT item_id FROM {s}.item_master WHERE is_sellable AND list_price > 0 "
         "AND std_cost > 0 AND list_price < std_cost"),
    Rule("DQ-008", "item_master", "Every item has a standard cost", "completeness", "warn", ("std_cost",),
         "SELECT item_id FROM {s}.item_master WHERE coalesce(std_cost, 0) = 0"),
    Rule("DQ-009", "item_master", "Weight and weight unit come together", "completeness", "reject",
         ("weight", "weight_uom"),
         "SELECT item_id FROM {s}.item_master WHERE (weight IS NULL) <> (coalesce(trim(weight_uom), '') = '')"),
    Rule("DQ-010", "item_master", "Cost is in line with the same subcategory", "validity", "warn",
         ("std_cost",),
         "SELECT item_id FROM (SELECT item_id, std_cost, median(std_cost) OVER (PARTITION BY subcategory_id) AS m "
         "FROM {s}.item_master WHERE std_cost > 0 AND subcategory_id IS NOT NULL) "
         "WHERE std_cost > 5 * m OR std_cost < m / 5"),
    Rule("DQ-033", "item_master", "No second item with the same attributes and a near-identical name",
         "uniqueness", "warn", ("record",),
         "SELECT DISTINCT b.item_id FROM {s}.item_master a JOIN {s}.item_master b "
         "ON a.item_id < b.item_id AND a.std_cost = b.std_cost AND a.list_price = b.list_price "
         "AND a.subcategory_id IS NOT DISTINCT FROM b.subcategory_id "
         "AND a.color IS NOT DISTINCT FROM b.color AND a.size IS NOT DISTINCT FROM b.size "
         "AND a.weight IS NOT DISTINCT FROM b.weight "
         "WHERE a.std_cost > 0 AND jaro_winkler_similarity(upper(a.description), upper(b.description)) >= 0.95"),
    # ---- bill of materials ----
    Rule("DQ-011", "bom", "Component exists in the material master", "integrity", "reject",
         ("component_item_id",),
         "SELECT bom_line_id FROM {s}.bom WHERE component_item_id IS NULL "
         "OR component_item_id NOT IN (SELECT item_id FROM {s}.item_master)"),
    Rule("DQ-012", "bom", "Parent exists in the material master", "integrity", "reject", ("parent_item_id",),
         "SELECT bom_line_id FROM {s}.bom WHERE parent_item_id IS NULL "
         "OR parent_item_id NOT IN (SELECT item_id FROM {s}.item_master)"),
    Rule("DQ-013", "bom", "No item is its own component, directly or indirectly", "consistency", "reject",
         ("component_item_id", "parent_item_id"), None),
    Rule("DQ-014", "bom", "Component quantity is positive", "validity", "reject", ("qty",),
         "SELECT bom_line_id FROM {s}.bom WHERE coalesce(qty, 0) <= 0"),
    Rule("DQ-015", "bom", "A component appears once per parent and start date", "uniqueness", "reject",
         ("record",),
         "SELECT bom_line_id FROM (SELECT bom_line_id, row_number() OVER (PARTITION BY parent_item_id, "
         "component_item_id, valid_from ORDER BY bom_line_id) AS n FROM {s}.bom) WHERE n > 1"),
    Rule("DQ-016", "bom", "Unit of measure is filled and exists", "validity", "reject", ("uom",),
         "SELECT bom_line_id FROM {s}.bom WHERE coalesce(trim(uom), '') = '' "
         "OR uom NOT IN (SELECT code FROM {s}.uom)"),
    Rule("DQ-017", "bom", "BOM unit matches the component's base unit", "consistency", "reject", ("uom",),
         "SELECT b.bom_line_id FROM {s}.bom b JOIN {s}.item_master i ON i.item_id = b.component_item_id "
         "WHERE trim(b.uom) <> '' AND trim(i.base_uom) <> '' AND b.uom <> i.base_uom"),
    Rule("DQ-018", "bom", "Quantity above 50 needs engineering review", "validity", "warn", ("qty",),
         "SELECT bom_line_id FROM {s}.bom WHERE qty > 50"),
    # ---- inventory ----
    Rule("DQ-019", "inventory", "Stock is not negative", "validity", "reject", ("qty_on_hand",),
         "SELECT item_id, location_id, shelf, bin FROM {s}.inventory WHERE qty_on_hand < 0"),
    Rule("DQ-020", "inventory", "Stock belongs to a known item", "integrity", "reject", ("item_id",),
         "SELECT item_id, location_id, shelf, bin FROM {s}.inventory "
         "WHERE item_id NOT IN (SELECT item_id FROM {s}.item_master)"),
    Rule("DQ-021", "inventory", "One stock row per item and bin", "uniqueness", "reject", ("record",),
         "SELECT item_id, location_id, shelf, bin FROM {s}.inventory GROUP BY ALL HAVING count(*) > 1"),
    Rule("DQ-022", "inventory", "Bin quantity is plausible for the item", "validity", "warn", ("qty_on_hand",),
         "SELECT v.item_id, v.location_id, v.shelf, v.bin FROM {s}.inventory v "
         "JOIN {s}.item_master i USING (item_id) WHERE v.qty_on_hand > greatest(2000, 100 * i.safety_stock)"),
    # ---- vendors and purchasing ----
    Rule("DQ-023", "vendor", "Vendor appears once", "uniqueness", "reject", ("record",),
         _duplicates("vendor", "vendor_id", NORM_VENDOR.format(c="name"))),
    Rule("DQ-024", "vendor", "Vendor has a city, postal code and country", "completeness", "reject",
         ("city", "postal_code", "country"),
         "SELECT vendor_id FROM {s}.vendor WHERE coalesce(trim(city), '') = '' "
         "OR coalesce(trim(postal_code), '') = '' OR coalesce(trim(country), '') = ''"),
    Rule("DQ-025", "info_record", "Info record points to a known item and vendor", "integrity", "reject",
         ("item_id", "vendor_id"),
         "SELECT item_id, vendor_id FROM {s}.info_record "
         "WHERE item_id NOT IN (SELECT item_id FROM {s}.item_master) "
         "OR vendor_id NOT IN (SELECT vendor_id FROM {s}.vendor)"),
    Rule("DQ-026", "po_line", "Due date is not before the order date", "consistency", "warn", ("due_date",),
         "SELECT l.po_line_id FROM {s}.po_line l JOIN {s}.po_header h USING (po_id) WHERE l.due_date < h.order_date"),
    Rule("DQ-027", "po_line", "Line total equals quantity times price", "consistency", "reject",
         ("line_total", "unit_price", "qty"),
         "SELECT po_line_id FROM {s}.po_line WHERE abs(line_total - qty * unit_price) > 0.01"),
    Rule("DQ-028", "po_line", "Line has a purchase order and a known item", "integrity", "reject",
         ("po_id", "item_id"),
         "SELECT po_line_id FROM {s}.po_line WHERE po_id NOT IN (SELECT po_id FROM {s}.po_header) "
         "OR item_id NOT IN (SELECT item_id FROM {s}.item_master)"),
    Rule("DQ-029", "so_line", "Line total equals quantity times net price", "consistency", "reject",
         ("line_total", "unit_price", "qty", "discount"),
         "SELECT so_line_id FROM {s}.so_line "
         "WHERE abs(line_total - qty * unit_price * (1 - discount)) > 0.01"),
    Rule("DQ-030", "so_line", "Order quantity is positive", "validity", "reject", ("qty",),
         "SELECT so_line_id FROM {s}.so_line WHERE coalesce(qty, 0) <= 0"),
    Rule("DQ-031", "po_header", "Purchase order has a known vendor", "integrity", "reject", ("vendor_id",),
         "SELECT po_id FROM {s}.po_header WHERE vendor_id NOT IN (SELECT vendor_id FROM {s}.vendor)"),
    Rule("DQ-032", "so_header", "Sales order has a known customer", "integrity", "reject", ("customer_id",),
         "SELECT so_id FROM {s}.so_header WHERE customer_id NOT IN (SELECT customer_id FROM {s}.customer)"),
]
