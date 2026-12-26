-- Margin uses the standard cost in force on the order date. A line with no cost
-- period for that date falls back to today's cost and says so in cost_basis.
with costed as (
    select
        s.*,
        coalesce(c.standard_cost, m.standard_cost)                          as unit_cost,
        case when c.standard_cost is null then 'current' else 'order date' end as cost_basis
    from {{ ref('stg_sales_line') }} s
    left join {{ ref('dim_material') }} m using (material_id)
    left join {{ ref('stg_product_cost') }} c
        on c.material_id = s.material_id
        and s.order_date >= c.valid_from
        and s.order_date <= coalesce(c.valid_to, cast('9999-12-31' as date))
)
select
    costed.so_line_id,
    costed.sales_order_id,
    costed.material_id,
    costed.customer_id,
    costed.territory_id,
    costed.order_date,
    costed.due_date,
    costed.ship_date,
    costed.is_online,
    costed.quantity,
    costed.unit_price,
    costed.discount,
    costed.net_amount,
    t.territory,
    costed.unit_cost,
    costed.cost_basis,
    costed.quantity * costed.unit_cost                        as standard_cost_amount,
    costed.net_amount - costed.quantity * costed.unit_cost    as gross_margin,
    costed.ship_date <= costed.due_date                       as shipped_on_time
from costed
left join {{ ref('stg_territory') }} t using (territory_id)
