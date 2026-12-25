select
    *,
    status = 4                                      as is_complete,
    status in (1, 2)                                as is_open,
    date_diff('day', order_date, ship_date)         as days_to_ship,
    ship_date <= due_date                           as shipped_on_time
from {{ ref('stg_purchase_line') }}
