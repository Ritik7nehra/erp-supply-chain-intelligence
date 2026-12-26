-- Two costs in force on the same day would repeat sales lines in the margin join.
select a.material_id, a.valid_from, b.valid_from as overlaps_with
from {{ ref('stg_product_cost') }} a
join {{ ref('stg_product_cost') }} b
    on b.material_id = a.material_id and b.valid_from > a.valid_from
where coalesce(a.valid_to, cast('9999-12-31' as date)) >= b.valid_from
