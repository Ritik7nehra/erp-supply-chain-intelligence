select distinct item_id, dept_id, cat_id from {{ source('raw_retail', 'sales_wide') }}
