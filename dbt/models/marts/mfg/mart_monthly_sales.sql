select
    date_trunc('month', s.order_date)::date     as month,
    coalesce(m.category, 'Uncategorised')       as category,
    coalesce(s.territory, 'Unknown')            as territory,
    case when s.is_online then 'Online' else 'Reseller' end as channel,
    count(distinct s.sales_order_id)            as orders,
    sum(s.quantity)                             as units,
    sum(s.net_amount)                           as revenue,
    sum(s.gross_margin)                         as gross_margin
from {{ ref('fct_sales_order_line') }} s
left join {{ ref('dim_material') }} m using (material_id)
group by all
