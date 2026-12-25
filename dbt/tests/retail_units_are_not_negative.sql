select * from {{ ref('fct_daily_sales') }} where units < 0
