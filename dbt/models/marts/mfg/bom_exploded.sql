-- Every component under every assembly, with the quantity needed per one unit of
-- the top item. Only lines valid at the cutover date are used. The depth limit
-- stops a cycle from running forever; a test fails if it is ever reached.
with recursive lines as (
    select parent_material_id, component_material_id, quantity_per
    from {{ ref('stg_bom_item') }}
    where valid_from <= cast('{{ var("cutover_date") }}' as date)
      and valid_to   >= cast('{{ var("cutover_date") }}' as date)
),
walk (top_material_id, component_material_id, quantity, depth) as (
    select
        parent_material_id  as top_material_id,
        component_material_id,
        cast(quantity_per as double) as quantity,
        1 as depth
    from lines
    union all
    select
        w.top_material_id,
        l.component_material_id,
        w.quantity * cast(l.quantity_per as double),
        w.depth + 1
    from walk w
    join lines l on l.parent_material_id = w.component_material_id
    where w.depth < 15
)
select
    top_material_id,
    component_material_id,
    sum(quantity)  as quantity_per_top,
    min(depth)     as shallowest_level,
    max(depth)     as deepest_level
from walk
group by 1, 2
