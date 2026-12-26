select
    s.material_id,
    s.storage_location,
    l.storage_location_name,
    s.quantity,
    s.quantity * m.standard_cost  as stock_value
from {{ ref('stg_stock') }} s
left join {{ ref('dim_material') }} m using (material_id)
left join {{ ref('stg_storage_location') }} l using (storage_location)
