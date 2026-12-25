with mart as (select sum(revenue) as v from {{ ref('mart_monthly_sales') }}),
     lines as (select sum(line_total) as v from {{ source('raw_mfg', 'hist_so_line') }})
select mart.v as mart_revenue, lines.v as line_revenue
from mart, lines
where abs(mart.v - lines.v) > 0.5
