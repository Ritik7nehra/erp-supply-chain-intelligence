# Data quality rules

Generated from `pipeline/dq_rules.py`, which runs them. Do not edit by hand.

**reject**: the record cannot be loaded. **warn**: it loads and a person reviews it.

| ID | Table | Rule | Dimension | Severity | Fields |
|---|---|---|---|---|---|
| DQ-001 | item_master | Item number is unique | uniqueness | reject | record |
| DQ-002 | item_master | Item description is unique | uniqueness | reject | record |
| DQ-003 | item_master | Base unit of measure is filled | completeness | reject | base_uom |
| DQ-004 | item_master | Base unit of measure exists | validity | reject | base_uom |
| DQ-005 | item_master | Description is filled | completeness | reject | description |
| DQ-006 | item_master | Standard cost is not negative | validity | reject | std_cost |
| DQ-007 | item_master | Sellable items are priced at or above cost | consistency | warn | std_cost, list_price |
| DQ-008 | item_master | Every item has a standard cost | completeness | warn | std_cost |
| DQ-009 | item_master | Weight and weight unit come together | completeness | reject | weight, weight_uom |
| DQ-010 | item_master | Cost is in line with the same subcategory | validity | warn | std_cost |
| DQ-011 | bom | Component exists in the material master | integrity | reject | component_item_id |
| DQ-012 | bom | Parent exists in the material master | integrity | reject | parent_item_id |
| DQ-013 | bom | No item is its own component, directly or indirectly | consistency | reject | component_item_id, parent_item_id |
| DQ-014 | bom | Component quantity is positive | validity | reject | qty |
| DQ-015 | bom | A component appears once per parent and start date | uniqueness | reject | record |
| DQ-016 | bom | Unit of measure is filled and exists | validity | reject | uom |
| DQ-017 | bom | BOM unit matches the component's base unit | consistency | reject | uom |
| DQ-018 | bom | Quantity above 50 needs engineering review | validity | warn | qty |
| DQ-019 | inventory | Stock is not negative | validity | reject | qty_on_hand |
| DQ-020 | inventory | Stock belongs to a known item | integrity | reject | item_id |
| DQ-021 | inventory | One stock row per item and bin | uniqueness | reject | record |
| DQ-022 | inventory | Bin quantity is plausible for the item | validity | warn | qty_on_hand |
| DQ-023 | vendor | Vendor appears once | uniqueness | reject | record |
| DQ-024 | vendor | Vendor has a city, postal code and country | completeness | reject | city, postal_code, country |
| DQ-025 | info_record | Info record points to a known item and vendor | integrity | reject | item_id, vendor_id |
| DQ-026 | po_line | Due date is not before the order date | consistency | warn | due_date |
| DQ-027 | po_line | Line total equals quantity times price | consistency | reject | line_total, unit_price, qty |
| DQ-028 | po_line | Line has a purchase order and a known item | integrity | reject | po_id, item_id |
| DQ-029 | so_line | Line total equals quantity times net price | consistency | reject | line_total, unit_price, qty, discount |
| DQ-030 | so_line | Order quantity is positive | validity | reject | qty |
| DQ-031 | po_header | Purchase order has a known vendor | integrity | reject | vendor_id |
| DQ-032 | so_header | Sales order has a known customer | integrity | reject | customer_id |
| DQ-033 | item_master | No second item with the same attributes and a near-identical name | uniqueness | warn | record |
