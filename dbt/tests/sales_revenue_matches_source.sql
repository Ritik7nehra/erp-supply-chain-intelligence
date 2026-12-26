-- The monthly mart must add up to the loaded order lines, and its margin to the line margins.
with mart as (select sum(revenue) as revenue, sum(gross_margin) as margin from {{ ref('mart_monthly_sales') }}),
     source_lines as (select sum(line_total) as revenue from {{ source('raw_mfg', 'hist_so_line') }}),
     fact as (select sum(gross_margin) as margin from {{ ref('fct_sales_order_line') }})
select mart.revenue, source_lines.revenue as source_revenue, mart.margin, fact.margin as line_margin
from mart, source_lines, fact
where abs(mart.revenue - source_lines.revenue) > 0.5 or abs(mart.margin - fact.margin) > 0.5
