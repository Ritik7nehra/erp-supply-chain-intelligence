-- Weekly units with that week's shelf price. Weeks with no price mean the item
-- was not on sale in that store, so they are left out rather than counted as zero.
-- Only complete seven-day weeks outside the holdout are kept.
with weekly as (
    select s.item_id, s.store_id, c.wm_yr_wk,
           min(c.date) as week_start,
           sum(s.units) as units,
           count(*) as days,
           max(case when c.event_name is not null then 1 else 0 end) as has_event,
           sum(case d.state_id when 'CA' then c.snap_CA when 'TX' then c.snap_TX else c.snap_WI end) as snap_days
    from {{ ref('fct_daily_sales') }} s
    join {{ ref('dim_calendar') }} c using (day_index)
    join {{ ref('dim_store') }} d using (store_id)
    where not s.is_holdout
    group by 1, 2, 3
)
select w.item_id, w.store_id, w.wm_yr_wk, w.week_start, w.units, w.has_event, w.snap_days, p.sell_price
from weekly w
join {{ ref('stg_sell_price') }} p using (store_id, item_id, wm_yr_wk)
where w.days = 7
