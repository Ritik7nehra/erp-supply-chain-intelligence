select
    'd_' || row_number() over (order by date)          as d,
    row_number() over (order by date)                  as day_index,
    date, wm_yr_wk, weekday, wday, month, year,
    event_name_1 as event_name, event_type_1 as event_type,
    snap_CA, snap_TX, snap_WI
from {{ source('raw_retail', 'calendar') }}
