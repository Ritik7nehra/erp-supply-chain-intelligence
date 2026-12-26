-- Title: Is revenue growing?
-- Skills: LAG for month-on-month and year-on-year change, a three-month moving average
WITH period AS (
    SELECT CAST(max(month) - INTERVAL 11 MONTH AS DATE) AS first_month, max(month) AS last_month
    FROM mfg_marts.mart_monthly_sales WHERE channel = 'Reseller'
),
monthly AS (
    SELECT month, sum(revenue) AS revenue FROM mfg_marts.mart_monthly_sales GROUP BY 1
),
trend AS (  -- computed over all months, so the first month shown still has a year to compare with
    SELECT month, revenue,
           revenue / lag(revenue) OVER (ORDER BY month) - 1 AS on_month,
           revenue / lag(revenue, 12) OVER (ORDER BY month) - 1 AS on_year,
           avg(revenue) OVER (ORDER BY month ROWS BETWEEN 2 PRECEDING AND CURRENT ROW) AS average_3,
           lag(revenue, 12) OVER (ORDER BY month) AS year_before
    FROM monthly
)
SELECT strftime(t.month, '%Y-%m') AS month,
       round(t.revenue) AS revenue,
       round(100 * t.on_month, 1) AS on_month_pct,
       round(100 * t.on_year, 1) AS on_year_pct,
       round(t.average_3) AS three_month_average_revenue,
       sum(t.year_before) OVER () AS _revenue_year_before
FROM trend t, period p
WHERE t.month BETWEEN p.first_month AND p.last_month
ORDER BY t.month
