-- Product category from the old item master, keyed the SAP way.
select
    lpad(cast(item_id as varchar), 18, '0')  as material_id,
    category,
    subcategory
from {{ source('raw_mfg', 'hist_item_master') }}
