-- Standard cost of each material over time. valid_to is empty for the cost in force now.
select
    lpad(cast(item_id as varchar), 18, '0')  as material_id,
    valid_from,
    valid_to,
    standard_cost
from {{ source('raw_mfg', 'hist_product_cost') }}
