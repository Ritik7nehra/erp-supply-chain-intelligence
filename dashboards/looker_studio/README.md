# Looker Studio (formerly Data Studio)

Not built or tested in Looker Studio (it needs a Google sign-in). To build it:

1. Create the CSV files with `python -m pipeline.bi_extracts`.
2. In Looker Studio choose Create > Data source > File upload and add
   `fact_retail_month.csv` and `fact_forecast_daily.csv` from `../powerbi/data/`.
   For manufacturer sales, upload the flat file `mfg_sales_month.csv` (below).
3. Set `month` and `date` to Date, and `units` and `revenue` to Number with Sum.
4. Suggested report: scorecards for revenue and units; a time series of revenue
   broken down by `state_id`; a bar of revenue by `cat_id`; controls for store,
   department and date range.

`mfg_sales_month.csv` has one row per month, category, territory and channel.

Uploading sends the data to Google. These files are sample data with customer
names removed; check that before using anything else.
