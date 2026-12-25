# Source-to-target mapping

Generated from `pipeline/mapping.py`, which also builds the load. Do not edit by hand.

Tables are a simplified subset of their SAP namesakes.

| Table | Holds | Key |
|---|---|---|
| [MARA](#mara) | Material master, general data | MATNR |
| [MAKT](#makt) | Material descriptions | MATNR, SPRAS |
| [MARC](#marc) | Material master, plant data | MATNR, WERKS |
| [MBEW](#mbew) | Material valuation | MATNR, BWKEY |
| [KONP](#konp) | Sales list price conditions | MATNR |
| [MARD](#mard) | Storage location stock | MATNR, WERKS, LGORT |
| [LFA1](#lfa1) | Vendor master, general | LIFNR |
| [LFM1](#lfm1) | Vendor purchasing organisation data | LIFNR, EKORG |
| [EINA](#eina) | Purchasing info record, general | INFNR |
| [EINE](#eine) | Purchasing info record, organisation data | INFNR, EKORG |
| [KNA1](#kna1) | Customer master, general | KUNNR |
| [MAST](#mast) | Material to BOM link | MATNR, STLNR |
| [STKO](#stko) | BOM header | STLNR |
| [STPO](#stpo) | BOM items | STLNR, STLKN |
| [CRHD](#crhd) | Work centres | ARBPL |
| [MAPL](#mapl) | Material to routing link | MATNR, PLNNR |
| [PLKO](#plko) | Routing header | PLNNR |
| [PLPO](#plpo) | Routing operations | PLNNR, VORNR |
| [EKKO](#ekko) | Open purchase order headers | EBELN |
| [EKPO](#ekpo) | Open purchase order items | EBELN, EBELP |
| [VBAK](#vbak) | Open sales order headers | VBELN |
| [VBAP](#vbap) | Open sales order items | VBELN, POSNR |

## MARA

Material master, general data.

| Field | Type | Length | Mandatory | Source | Rule |
|---|---|---|---|---|---|
| MANDT | VARCHAR | 3 | Yes |  | Constant client 100 |
| MATNR | VARCHAR | 18 | Yes | item_master.item_id | Zero-pad to 18 |
| BISMT | VARCHAR | 18 | Yes | item_master.item_no | Old material number |
| MTART | VARCHAR | 4 | Yes | item_master.is_made, is_sellable | Made+sold=FERT, made=HALB, sold=HAWA, else ROH |
| MBRSH | VARCHAR | 1 | Yes |  | Constant: mechanical engineering |
| MATKL | VARCHAR | 9 | Yes | item_master.subcategory_id | SC + subcategory, GEN when none |
| MEINS | VARCHAR | 3 | Yes | item_master.base_uom | Direct |
| BRGEW | DECIMAL(13,3) |  |  | item_master.weight | Direct |
| GEWEI | VARCHAR | 3 |  | item_master.weight_uom | Direct |
| GROES | VARCHAR | 32 |  | item_master.size, size_uom | Concatenate size and unit |
| ERSDA | DATE |  | Yes | item_master.sell_start | Direct |
| LVORM | VARCHAR | 1 |  | item_master.sell_end | Flag for deletion when sales ended before cutover |

## MAKT

Material descriptions.

| Field | Type | Length | Mandatory | Source | Rule |
|---|---|---|---|---|---|
| MANDT | VARCHAR | 3 | Yes |  | Constant client 100 |
| MATNR | VARCHAR | 18 | Yes | item_master.item_id | Direct |
| SPRAS | VARCHAR | 1 | Yes |  | Constant: English |
| MAKTX | VARCHAR | 40 | Yes | item_master.description | Direct |

## MARC

Material master, plant data.

| Field | Type | Length | Mandatory | Source | Rule |
|---|---|---|---|---|---|
| MANDT | VARCHAR | 3 | Yes |  | Constant client 100 |
| MATNR | VARCHAR | 18 | Yes | item_master.item_id | Direct |
| WERKS | VARCHAR | 4 | Yes |  | Single plant |
| DISMM | VARCHAR | 2 | Yes |  | Reorder point planning |
| MINBE | BIGINT |  |  | item_master.reorder_point | Direct |
| EISBE | BIGINT |  |  | item_master.safety_stock | Direct |
| BESKZ | VARCHAR | 1 | Yes | item_master.is_made | E in-house, F external |
| DZEIT | BIGINT |  |  | item_master.days_to_make | Direct |
| PLIFZ | BIGINT |  |  | info_record.lead_time_days | Shortest vendor lead time |

## MBEW

Material valuation.

| Field | Type | Length | Mandatory | Source | Rule |
|---|---|---|---|---|---|
| MANDT | VARCHAR | 3 | Yes |  | Constant client 100 |
| MATNR | VARCHAR | 18 | Yes | item_master.item_id | Direct |
| BWKEY | VARCHAR | 4 | Yes |  | Valuation area = plant |
| VPRSV | VARCHAR | 1 | Yes |  | Standard price control |
| STPRS | DECIMAL(19,4) |  | Yes | item_master.std_cost | Direct |
| PEINH | BIGINT |  | Yes |  | Price per one unit |
| BKLAS | VARCHAR | 4 | Yes | derived MTART | Valuation class |

## KONP

Sales list price conditions.

| Field | Type | Length | Mandatory | Source | Rule |
|---|---|---|---|---|---|
| MANDT | VARCHAR | 3 | Yes |  | Constant client 100 |
| KSCHL | VARCHAR | 4 | Yes |  | Base price condition |
| VKORG | VARCHAR | 4 | Yes |  | Single sales organisation |
| MATNR | VARCHAR | 18 | Yes | item_master.item_id | Direct |
| KBETR | DECIMAL(19,4) |  | Yes | item_master.list_price | Direct |
| KONWA | VARCHAR | 5 | Yes |  | Constant currency |

## MARD

Storage location stock.

| Field | Type | Length | Mandatory | Source | Rule |
|---|---|---|---|---|---|
| MANDT | VARCHAR | 3 | Yes |  | Constant client 100 |
| MATNR | VARCHAR | 18 | Yes | inventory.item_id | Direct |
| WERKS | VARCHAR | 4 | Yes |  | Single plant |
| LGORT | VARCHAR | 4 | Yes | inventory.location_id | L + location |
| LABST | DECIMAL(13,3) |  | Yes | inventory.qty_on_hand | Sum over shelves and bins |

## LFA1

Vendor master, general.

| Field | Type | Length | Mandatory | Source | Rule |
|---|---|---|---|---|---|
| MANDT | VARCHAR | 3 | Yes |  | Constant client 100 |
| LIFNR | VARCHAR | 10 | Yes | vendor.vendor_id | Zero-pad to 10 |
| NAME1 | VARCHAR | 35 | Yes | vendor.name | First 35 |
| NAME2 | VARCHAR | 35 |  | vendor.name | Overflow |
| STRAS | VARCHAR | 35 |  | vendor.address_line1 | Direct |
| ORT01 | VARCHAR | 35 | Yes | vendor.city | Direct |
| PSTLZ | VARCHAR | 10 | Yes | vendor.postal_code | Direct |
| REGIO | VARCHAR | 3 |  | vendor.region | Direct |
| LAND1 | VARCHAR | 3 | Yes | vendor.country | Direct |
| SPERR | VARCHAR | 1 |  | vendor.active | Block inactive vendors |

## LFM1

Vendor purchasing organisation data.

| Field | Type | Length | Mandatory | Source | Rule |
|---|---|---|---|---|---|
| MANDT | VARCHAR | 3 | Yes |  | Constant client 100 |
| LIFNR | VARCHAR | 10 | Yes | vendor.vendor_id | Direct |
| EKORG | VARCHAR | 4 | Yes |  | Single purchasing organisation |
| WAERS | VARCHAR | 5 | Yes |  | Constant currency |

## EINA

Purchasing info record, general.

| Field | Type | Length | Mandatory | Source | Rule |
|---|---|---|---|---|---|
| MANDT | VARCHAR | 3 | Yes |  | Constant client 100 |
| INFNR | VARCHAR | 10 | Yes |  | Generated |
| MATNR | VARCHAR | 18 | Yes | info_record.item_id | Direct |
| LIFNR | VARCHAR | 10 | Yes | info_record.vendor_id | Direct |

## EINE

Purchasing info record, organisation data.

| Field | Type | Length | Mandatory | Source | Rule |
|---|---|---|---|---|---|
| MANDT | VARCHAR | 3 | Yes |  | Constant client 100 |
| INFNR | VARCHAR | 10 | Yes |  | Generated |
| EKORG | VARCHAR | 4 | Yes |  | Direct |
| APLFZ | BIGINT |  |  | info_record.lead_time_days | Direct |
| NETPR | DECIMAL(19,4) |  | Yes | info_record.std_price | Direct |
| MINBM | BIGINT |  |  | info_record.min_qty | Direct |
| BPRME | VARCHAR | 3 | Yes | info_record.order_uom | Direct |

## KNA1

Customer master, general.

| Field | Type | Length | Mandatory | Source | Rule |
|---|---|---|---|---|---|
| MANDT | VARCHAR | 3 | Yes |  | Constant client 100 |
| KUNNR | VARCHAR | 10 | Yes | customer.customer_id | Zero-pad to 10 |
| KTOKD | VARCHAR | 4 | Yes | customer.customer_type | Account group |
| NAME1 | VARCHAR | 35 | Yes | customer.name | First 35 |
| NAME2 | VARCHAR | 35 |  | customer.name | Overflow |
| STRAS | VARCHAR | 35 |  | customer.address_line1 | Direct |
| ORT01 | VARCHAR | 35 |  | customer.city | Direct |
| PSTLZ | VARCHAR | 10 |  | customer.postal_code | Direct |
| REGIO | VARCHAR | 3 |  | customer.region | Direct |
| LAND1 | VARCHAR | 3 | Yes | customer.country | Direct |

## MAST

Material to BOM link.

| Field | Type | Length | Mandatory | Source | Rule |
|---|---|---|---|---|---|
| MANDT | VARCHAR | 3 | Yes |  | Constant client 100 |
| MATNR | VARCHAR | 18 | Yes | bom.parent_item_id | Direct |
| WERKS | VARCHAR | 4 | Yes |  | Direct |
| STLAN | VARCHAR | 1 | Yes |  | Production BOM |
| STLNR | VARCHAR | 8 | Yes |  | Generated |
| STLAL | VARCHAR | 2 | Yes |  | Single alternative |

## STKO

BOM header.

| Field | Type | Length | Mandatory | Source | Rule |
|---|---|---|---|---|---|
| MANDT | VARCHAR | 3 | Yes |  | Constant client 100 |
| STLNR | VARCHAR | 8 | Yes |  | Generated |
| STLAL | VARCHAR | 2 | Yes |  | Direct |
| BMENG | DECIMAL(13,3) |  | Yes |  | Quantities are per one unit |
| BMEIN | VARCHAR | 3 | Yes | item_master.base_uom (parent) | Direct |
| DATUV | DATE |  | Yes | bom.valid_from | Earliest line |

## STPO

BOM items.

| Field | Type | Length | Mandatory | Source | Rule |
|---|---|---|---|---|---|
| MANDT | VARCHAR | 3 | Yes |  | Constant client 100 |
| STLNR | VARCHAR | 8 | Yes |  | Generated |
| STLKN | VARCHAR | 8 | Yes | bom.bom_line_id | Direct |
| POSNR | VARCHAR | 4 | Yes |  | 10, 20, 30 |
| POSTP | VARCHAR | 1 | Yes |  | Stock item |
| IDNRK | VARCHAR | 18 | Yes | bom.component_item_id | Direct |
| MENGE | DECIMAL(13,3) |  | Yes | bom.qty | Direct |
| MEINS | VARCHAR | 3 | Yes | bom.uom | Direct |
| DATUV | DATE |  | Yes | bom.valid_from | Direct |
| DATUB | DATE |  | Yes | bom.valid_to | Open end = 9999-12-31 |

## CRHD

Work centres.

| Field | Type | Length | Mandatory | Source | Rule |
|---|---|---|---|---|---|
| MANDT | VARCHAR | 3 | Yes |  | Constant client 100 |
| ARBPL | VARCHAR | 8 | Yes | location.location_id | WC + location |
| WERKS | VARCHAR | 4 | Yes |  | Direct |
| KTEXT | VARCHAR | 40 | Yes | location.name | Direct |

## MAPL

Material to routing link.

| Field | Type | Length | Mandatory | Source | Rule |
|---|---|---|---|---|---|
| MANDT | VARCHAR | 3 | Yes |  | Constant client 100 |
| MATNR | VARCHAR | 18 | Yes | routing.item_id | Direct |
| WERKS | VARCHAR | 4 | Yes |  | Direct |
| PLNNR | VARCHAR | 8 | Yes |  | Generated |

## PLKO

Routing header.

| Field | Type | Length | Mandatory | Source | Rule |
|---|---|---|---|---|---|
| MANDT | VARCHAR | 3 | Yes |  | Constant client 100 |
| PLNTY | VARCHAR | 1 | Yes |  | Routing |
| PLNNR | VARCHAR | 8 | Yes |  | Generated |
| VERWE | VARCHAR | 3 | Yes |  | Production |
| STATU | VARCHAR | 3 | Yes |  | Released |

## PLPO

Routing operations.

| Field | Type | Length | Mandatory | Source | Rule |
|---|---|---|---|---|---|
| MANDT | VARCHAR | 3 | Yes |  | Constant client 100 |
| PLNNR | VARCHAR | 8 | Yes |  | Generated |
| VORNR | VARCHAR | 4 | Yes | routing.op_seq | Direct |
| ARBPL | VARCHAR | 8 | Yes | routing.location_id | Direct |
| VGW01 | DECIMAL(9,3) |  | Yes | routing.std_hours | Median actual hours |

## EKKO

Open purchase order headers.

| Field | Type | Length | Mandatory | Source | Rule |
|---|---|---|---|---|---|
| MANDT | VARCHAR | 3 | Yes |  | Constant client 100 |
| EBELN | VARCHAR | 10 | Yes | po_header.po_id | Direct |
| BSART | VARCHAR | 4 | Yes |  | Standard order |
| LIFNR | VARCHAR | 10 | Yes | po_header.vendor_id | Direct |
| EKORG | VARCHAR | 4 | Yes |  | Direct |
| BEDAT | DATE |  | Yes | po_header.order_date | Direct |

## EKPO

Open purchase order items.

| Field | Type | Length | Mandatory | Source | Rule |
|---|---|---|---|---|---|
| MANDT | VARCHAR | 3 | Yes |  | Constant client 100 |
| EBELN | VARCHAR | 10 | Yes | po_line.po_id | Direct |
| EBELP | VARCHAR | 5 | Yes |  | 10, 20, 30 |
| MATNR | VARCHAR | 18 | Yes | po_line.item_id | Direct |
| MENGE | DECIMAL(13,3) |  | Yes | po_line.qty | Direct |
| NETPR | DECIMAL(19,4) |  | Yes | po_line.unit_price | Direct |
| NETWR | DECIMAL(19,4) |  | Yes | po_line.line_total | Direct |
| EINDT | DATE |  | Yes | po_line.due_date | Delivery date |

## VBAK

Open sales order headers.

| Field | Type | Length | Mandatory | Source | Rule |
|---|---|---|---|---|---|
| MANDT | VARCHAR | 3 | Yes |  | Constant client 100 |
| VBELN | VARCHAR | 10 | Yes | so_header.so_id | Direct |
| AUART | VARCHAR | 4 | Yes |  | Standard order |
| VKORG | VARCHAR | 4 | Yes |  | Direct |
| KUNNR | VARCHAR | 10 | Yes | so_header.customer_id | Direct |
| ERDAT | DATE |  | Yes | so_header.order_date | Direct |
| VDATU | DATE |  | Yes | so_header.due_date | Requested delivery date |

## VBAP

Open sales order items.

| Field | Type | Length | Mandatory | Source | Rule |
|---|---|---|---|---|---|
| MANDT | VARCHAR | 3 | Yes |  | Constant client 100 |
| VBELN | VARCHAR | 10 | Yes | so_line.so_id | Direct |
| POSNR | VARCHAR | 6 | Yes |  | 10, 20, 30 |
| MATNR | VARCHAR | 18 | Yes | so_line.item_id | Direct |
| KWMENG | DECIMAL(15,3) |  | Yes | so_line.qty | Direct |
| NETPR | DECIMAL(19,4) |  | Yes | so_line.unit_price, discount | Price after discount |
| NETWR | DECIMAL(19,4) |  | Yes | so_line.line_total | Direct |
