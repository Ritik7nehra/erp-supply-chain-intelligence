-- Title: Which products deserve the closest planning? (ABC-XYZ)
-- Skills: CTEs, window running totals, cross join to keep months with no sales, coefficient of variation
-- ABC ranks products by revenue (A: first 80%, B: next 15%, C: last 5%).
-- XYZ ranks how steady monthly demand is (X: variation up to 0.5, Y: up to 1.0, Z: above).
WITH period AS (  -- the twelve months ending with the last month that has reseller orders
    SELECT CAST(max(month) - INTERVAL 11 MONTH AS DATE) AS first_month, max(month) AS last_month
    FROM mfg_marts.mart_monthly_sales WHERE channel = 'Reseller'
),
sold AS (
    SELECT s.material_id, CAST(date_trunc('month', s.order_date) AS DATE) AS month,
           sum(s.quantity) AS units, sum(s.net_amount) AS revenue
    FROM mfg_marts.fct_sales_order_line s, period p
    WHERE date_trunc('month', s.order_date) BETWEEN p.first_month AND p.last_month
    GROUP BY 1, 2
),
months AS (
    SELECT d.date AS month FROM mfg_marts.dim_date d, period p
    WHERE day(d.date) = 1 AND d.date BETWEEN p.first_month AND p.last_month
),
product AS (  -- a month without sales counts as zero, or steady demand would look steadier than it is
    SELECT m.material_id, sum(coalesce(s.revenue, 0)) AS revenue,
           stddev_pop(coalesce(s.units, 0)) / avg(coalesce(s.units, 0)) AS variation
    FROM (SELECT DISTINCT material_id FROM sold) m
    CROSS JOIN months
    LEFT JOIN sold s ON s.material_id = m.material_id AND s.month = months.month
    GROUP BY 1
),
ranked AS (
    SELECT *, revenue / sum(revenue) OVER () AS share,
           sum(revenue) OVER (ORDER BY revenue DESC, material_id) / sum(revenue) OVER () AS running_share
    FROM product
),
classed AS (
    SELECT revenue, share,
           CASE WHEN running_share - share < 0.80 THEN 'A'
                WHEN running_share - share < 0.95 THEN 'B' ELSE 'C' END AS abc,
           CASE WHEN variation <= 0.5 THEN 'X' WHEN variation <= 1.0 THEN 'Y' ELSE 'Z' END AS xyz
    FROM ranked
)
SELECT abc AS class,
       count(*) AS products,
       round(100 * sum(share), 1) AS revenue_pct,
       count(*) FILTER (WHERE xyz = 'X') AS steady_x,
       count(*) FILTER (WHERE xyz = 'Y') AS uneven_y,
       count(*) FILTER (WHERE xyz = 'Z') AS erratic_z
FROM classed
GROUP BY 1
ORDER BY 1
