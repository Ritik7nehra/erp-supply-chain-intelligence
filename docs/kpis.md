# KPI definitions

One definition per number, with where it is calculated. Table and column meanings are in the
[data dictionary](data_dictionary.md).

The manufacturer (AdventureWorks) and the retailer (M5 Walmart) are two different companies with no products in
common, so their figures are never added together or compared.

## Manufacturer

Headline figures cover the twelve months ending at the last month that has both online and reseller orders.
The sample's reseller orders stop before its online orders do.

| KPI | Definition | Calculated from | Watch out |
|---|---|---|---|
| Revenue | Sum of `net_amount`: line value after discount, without tax or freight | `fct_sales_order_line` | Order date, not ship or invoice date |
| Gross margin | Revenue minus `unit_cost` times quantity, where `unit_cost` is the standard cost **in force on the order date** | `fct_sales_order_line.gross_margin` | Standard cost, not actual cost. A line with no cost period uses today's cost and has `cost_basis = 'current'` |
| Gross margin % | Sum of gross margin divided by sum of revenue | dashboard, `measures.dax` | Never an average of line percentages |
| Sales orders | Distinct `sales_order_id` | `fct_sales_order_line` | Does not add up across categories: one order can hold several |
| Stock value | Quantity times **current** standard cost, at the cutover date 1 July 2025 | `fct_inventory.stock_value` | A position on one day, not a monthly figure |
| Daily demand | (Units sold in the last 365 days plus units used inside other products sold) divided by 365 | `mart_inventory_health` | Spare parts and finished goods both count |
| Days of cover | Units on hand divided by daily demand | `mart_inventory_health` | Empty when there is no demand |
| Items out of stock | Materials with nothing on hand and some demand, not flagged for deletion | `mart_inventory_health.stock_status` | |
| Vendor rejection rate | Rejected units divided by received units | `mart_vendor_scorecard` | |
| Days to ship | Average days from order to shipment on completed purchase lines | `mart_vendor_scorecard` | |

**On-time delivery is not reported.** Every sale and every completed purchase in the sample ships by its due date,
so the figure would always read 100%. A dbt test (`every_shipment_is_on_time`) warns if that ever stops being true.

## Retailer

| KPI | Definition | Calculated from | Watch out |
|---|---|---|---|
| Retail units | Units sold | `fct_daily_sales`, `mart_store_month` | The mart leaves out the 28 holdout days |
| Retail revenue | Units times that week's shelf price | `mart_store_month.revenue` | Shelf price, not what was paid after promotions |
| Forecast error (WRMSSE) | The M5 competition measure: scaled error over 12 levels of aggregation, weighted by dollar sales. Lower is better | `pipeline/wrmsse.py` | Measured on 28 days no model saw. It is a score, not a percentage |

## Migration

| KPI | Definition | Calculated from | Watch out |
|---|---|---|---|
| Field accuracy | Share of compared fields in the loaded SAP-style tables that equal the answer key, records matched on business keys | `pipeline/migrate.py` | Possible only because the damage was injected, so the right answer is known |
| Planted errors caught | Share of injected errors that at least one new rule finding points at | `pipeline/score.py` | Some error types are injected knowing no rule can see them |
| Unexplained rows | Source rows not accounted for as loaded, merged, removed, rejected or out of scope | `pipeline/migrate.py` | The target is 0 |
| Over-ordering value | Value of the purchase quantity that bad master data would have ordered beyond need | `pipeline/mrp.py` | A planning simulation, not a saving that happened |

## A definition that changed

Gross margin used to be calculated at today's standard cost for every order, however old. That overstated the cost of
old orders. The headline twelve months (May 2024 to April 2025) barely move, from 10.8% to 10.9%. Earlier years
move much more:

| Order year | Margin at today's cost | Margin at the cost on the order date |
|---|---|---|
| 2022 (from May) | 11.3% | 13.6% |
| 2023 | 2.9% | 9.3% |
| 2024 | 7.7% | 9.6% |
| 2025 (to June) | 17.1% | 17.1% |
| All years | 8.5% | 11.4% |
