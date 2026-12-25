select distinct store_id, state_id from {{ source('raw_retail', 'sales_wide') }}
