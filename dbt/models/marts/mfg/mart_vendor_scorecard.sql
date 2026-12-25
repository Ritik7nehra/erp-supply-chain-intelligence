select
    v.vendor_id,
    v.vendor_name,
    v.country,
    count(distinct l.purchase_order_id)                              as orders,
    sum(l.amount)                                                    as spend,
    avg(case when l.is_complete and l.shipped_on_time then cast(1 as double)
             when l.is_complete and not l.shipped_on_time then cast(0 as double) end) as on_time_rate,
    cast(sum(l.rejected_qty) as double) / nullif(sum(l.received_qty), 0) as rejection_rate,
    avg(case when l.is_complete then cast(l.days_to_ship as double) end) as avg_days_to_ship
from {{ ref('dim_vendor') }} v
join {{ ref('fct_purchase_order_line') }} l using (vendor_id)
group by 1, 2, 3
