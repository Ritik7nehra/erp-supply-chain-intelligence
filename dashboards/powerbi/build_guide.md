# Power BI build guide

Power BI Desktop runs only on Windows, so these steps have **not** been tested
there. A report with the pages below has been built in the Power BI service
instead (see the [project README](../../README.md#power-bi)). This folder holds
what is needed to build it: the data files, the model, the measures and a colour
theme. The finished, tested dashboard is
[`../supply_chain_dashboard.html`](../supply_chain_dashboard.html).

## 1. Load the data

Get data > Text/CSV, once for each file in `data/`. Create the files with
`python -m pipeline.bi_extracts`. Set `order_date`, `ship_date`, `month` and
`date` to type Date.

## 2. Model (star schema, single-direction, one-to-many)

| From (one side) | To (many side) |
|---|---|
| dim_date[date] | fact_sales[order_date] |
| dim_date[date] | fact_retail_month[month] |
| dim_date[date] | fact_forecast_daily[date] |
| dim_date[date] | fact_purchase[order_date] |
| dim_material[material_id] | fact_sales[material_id] |
| dim_material[material_id] | fact_purchase[material_id] |
| dim_material[material_id] | fact_inventory[material_id] |
| dim_customer[customer_id] | fact_sales[customer_id] |
| dim_vendor[vendor_id] | fact_purchase[vendor_id] |

Mark `dim_date` as the date table (Table tools > Mark as date table). Set
`material_id`, `customer_id` and `vendor_id` to Text so leading zeros survive.

## 3. Measures and theme

Add each block of `measures.dax` with New measure. Apply `theme.json` with
View > Themes > Browse for themes.

## 4. Pages

| Page | Visuals |
|---|---|
| Executive | Cards: Revenue, Margin %, Orders, Stock Value. Line: Revenue by dim_date[year_month] with is_online as legend. Bar: Revenue by dim_material[category]. |
| Supply | Table: dim_vendor[vendor_name], Purchase Spend, Rejection Rate %. Bar: Stock Value by fact_inventory[storage_location_name]. |
| Retail | Line: Retail Revenue by year_month, legend state_id. Matrix: dept_id by year, Retail Units. Line: actual and forecast by date. |
| Map | Map visual with dim_customer latitude and longitude, size Revenue. Second page layer for dim_vendor, size Purchase Spend. |
| Self-service | Slicers for year, category, territory, state. One decomposition tree on Revenue. |

The two on-time measures are in `measures.dax` for completeness. Every shipment
in the AdventureWorks sample meets its due date, so they always read 100%.

## 5. Checks before sharing

Compare these with the HTML dashboard: Revenue for the headline twelve months,
Stock Value, and Retail Revenue for one complete year.

Do not add customer names to any visual: individuals have none in these files,
and it should stay that way.
