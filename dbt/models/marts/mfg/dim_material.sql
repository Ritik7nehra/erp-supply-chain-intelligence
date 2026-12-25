select
    s.*,
    h.category,
    h.subcategory
from {{ ref('stg_material') }} s
left join {{ source('raw_mfg', 'hist_item_master') }} h
    on lpad(cast(h.item_id as varchar), 18, '0') = s.material_id
