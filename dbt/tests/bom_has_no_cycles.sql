-- A cycle would make the walk run to its depth limit, and would put an item
-- underneath itself.
select top_material_id, component_material_id, deepest_level
from {{ ref('bom_exploded') }}
where top_material_id = component_material_id or deepest_level >= 15
