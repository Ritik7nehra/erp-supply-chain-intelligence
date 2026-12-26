-- One row per calendar day. Power BI needs an unbroken date table for time intelligence.
with days as (
    {{ dbt.date_spine('day',
                      "cast('" ~ var('calendar_start') ~ "' as date)",
                      "cast('" ~ var('calendar_end') ~ "' as date)") }}
)
select
    cast(date_day as date)                  as date,
    cast(extract(year from date_day) as int)     as year,
    cast(extract(month from date_day) as int)    as month_number,
    case cast(extract(month from date_day) as int)
        when 1 then 'Jan' when 2 then 'Feb' when 3 then 'Mar' when 4 then 'Apr'
        when 5 then 'May' when 6 then 'Jun' when 7 then 'Jul' when 8 then 'Aug'
        when 9 then 'Sep' when 10 then 'Oct' when 11 then 'Nov' else 'Dec' end as month_name,
    cast(cast(extract(year from date_day) as int) as varchar) || '-'
        || lpad(cast(cast(extract(month from date_day) as int) as varchar), 2, '0') as year_month,
    cast(extract(quarter from date_day) as int)  as quarter
from days
