-- 30,490 item-store series, 1,969 days each, no gaps and no repeats.
select item_id, store_id, count(*) as days, count(distinct day_index) as distinct_days
from {{ ref('fct_daily_sales') }}
group by 1, 2
having count(*) <> 1969 or count(distinct day_index) <> 1969
