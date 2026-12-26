select
    date_trunc('month', c.date)::date as month,
    s.store_id,
    st.state_id,
    i.cat_id,
    i.dept_id,
    sum(s.units)                      as units,
    -- Prices have two decimals. Summing them as exact numbers gives the same total on every run.
    sum(cast(s.units * p.sell_price as decimal(18, 2)))  as revenue
from {{ ref('fct_daily_sales') }} s
join {{ ref('dim_calendar') }} c using (day_index)
join {{ ref('dim_item') }} i using (item_id)
join {{ ref('dim_store') }} st using (store_id)
left join {{ ref('stg_sell_price') }} p
    on p.store_id = s.store_id and p.item_id = s.item_id and p.wm_yr_wk = c.wm_yr_wk
where not s.is_holdout
group by all
