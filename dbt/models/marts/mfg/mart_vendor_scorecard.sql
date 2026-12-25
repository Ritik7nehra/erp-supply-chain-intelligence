select
    v.vendor_id,
    v.vendor_name,
    v.country,
    count(distinct l.purchase_order_id)                              as orders,
    sum(l.amount)                                                    as spend,
    avg(cast(l.shipped_on_time as int)) filter (where l.is_complete) as on_time_rate,
    sum(l.rejected_qty) / nullif(sum(l.received_qty), 0)             as rejection_rate,
    avg(l.days_to_ship) filter (where l.is_complete)                 as avg_days_to_ship
from {{ ref('dim_vendor') }} v
join {{ ref('fct_purchase_order_line') }} l using (vendor_id)
group by 1, 2, 3
