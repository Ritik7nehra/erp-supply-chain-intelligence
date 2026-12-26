-- One row per item and store, with the groups each belongs to.
select item_id, store_id, dept_id, cat_id, state_id
from {{ source('raw_retail', 'sales_wide') }}
