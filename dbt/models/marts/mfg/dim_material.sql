select
    s.*,
    h.category,
    h.subcategory
from {{ ref('stg_material') }} s
left join {{ ref('stg_item_category') }} h using (material_id)
