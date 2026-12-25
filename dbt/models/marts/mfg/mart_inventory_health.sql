-- Demand per material over the last year of history: what was sold, plus what
-- was consumed as a component of what was sold (through the exploded BOM).
with sold as (
    select material_id, sum(quantity) as qty
    from {{ ref('fct_sales_order_line') }}
    where order_date > cast('{{ var("cutover_date") }}' as date) - {{ var("history_days") }}
      and order_date <= cast('{{ var("cutover_date") }}' as date)
    group by 1
),
dependent as (
    select b.component_material_id as material_id, sum(s.qty * b.quantity_per_top) as qty
    from sold s
    join {{ ref('bom_exploded') }} b on b.top_material_id = s.material_id
    group by 1
),
stock as (
    select material_id, sum(quantity) as on_hand, sum(stock_value) as stock_value
    from {{ ref('fct_inventory') }} group by 1
),
joined as (
    select
        m.material_id,
        m.legacy_item_number,
        m.description,
        m.material_type,
        m.procurement_type,
        m.reorder_point,
        m.safety_stock,
        coalesce(k.on_hand, 0)                                          as on_hand,
        coalesce(k.stock_value, 0)                                      as stock_value,
        coalesce(sold.qty, 0)                                           as direct_demand,
        coalesce(d.qty, 0)                                              as dependent_demand,
        cast(coalesce(sold.qty, 0) + coalesce(d.qty, 0) as double) / {{ var("history_days") }} as daily_demand
    from {{ ref('dim_material') }} m
    left join stock k using (material_id)
    left join sold using (material_id)
    left join dependent d using (material_id)
    where not m.is_flagged_for_deletion
)
select
    *,
    case when daily_demand > 0 then on_hand / daily_demand end as days_of_cover,
    case
        when on_hand = 0 and daily_demand > 0                    then 'Out of stock'
        when on_hand < reorder_point and daily_demand > 0        then 'Below reorder point'
        when daily_demand = 0 and on_hand > 0                    then 'No demand'
        when daily_demand > 0 and on_hand / daily_demand > 365   then 'Excess'
        else 'Healthy'
    end as stock_status
from joined
