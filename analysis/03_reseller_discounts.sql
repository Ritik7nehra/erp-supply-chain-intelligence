-- Title: Do discounts explain the losses on reseller sales?
-- Skills: CASE bands, conditional aggregation
WITH period AS (
    SELECT CAST(max(month) - INTERVAL 11 MONTH AS DATE) AS first_month, max(month) AS last_month
    FROM mfg_marts.mart_monthly_sales WHERE channel = 'Reseller'
),
lines AS (
    SELECT s.net_amount, s.gross_margin,
           CASE WHEN s.discount = 0 THEN 1 WHEN s.discount <= 0.05 THEN 2
                WHEN s.discount <= 0.10 THEN 3 WHEN s.discount <= 0.20 THEN 4 ELSE 5 END AS band
    FROM mfg_marts.fct_sales_order_line s, period p
    WHERE NOT s.is_online AND date_trunc('month', s.order_date) BETWEEN p.first_month AND p.last_month
)
SELECT CASE band WHEN 1 THEN 'No discount' WHEN 2 THEN 'Up to 5%' WHEN 3 THEN 'Over 5%, up to 10%'
                 WHEN 4 THEN 'Over 10%, up to 20%' ELSE 'Over 20%' END AS discount,
       count(*) AS order_lines,
       round(sum(net_amount)) AS revenue,
       round(sum(gross_margin)) AS margin,
       round(100 * sum(gross_margin) / sum(net_amount), 1) AS margin_pct
FROM lines
GROUP BY band
ORDER BY band
