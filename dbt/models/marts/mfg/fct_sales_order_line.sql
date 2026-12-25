-- Margin uses today's standard cost, not the cost at the time of sale.
select
    s.*,
    t.territory,
    s.quantity * m.standard_cost                   as standard_cost_amount,
    s.net_amount - s.quantity * m.standard_cost    as gross_margin,
    s.ship_date <= s.due_date                      as shipped_on_time
from {{ ref('stg_sales_line') }} s
left join {{ ref('dim_material') }} m using (material_id)
left join {{ source('raw_mfg', 'ref_territory') }} t using (territory_id)
