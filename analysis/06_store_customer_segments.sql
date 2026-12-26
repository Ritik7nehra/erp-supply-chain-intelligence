-- Title: Which store customers are we at risk of losing? (RFM)
-- Skills: recency, frequency and value scores with CUME_DIST, so equal customers score the same
WITH today AS (
    SELECT max(order_date) + 1 AS day FROM mfg_marts.fct_sales_order_line
),
store AS (
    SELECT s.customer_id,
           date_diff('day', max(s.order_date), any_value(t.day)) AS days_since,
           count(DISTINCT s.sales_order_id) AS orders,
           sum(s.net_amount) AS revenue
    FROM mfg_marts.fct_sales_order_line s
    JOIN mfg_marts.dim_customer c USING (customer_id)
    CROSS JOIN today t
    WHERE c.customer_type = 'Store'
    GROUP BY 1
),
scored AS (  -- 1 (lowest fifth) to 5 (highest)
    SELECT *, ceil(5 * cume_dist() OVER (ORDER BY days_since DESC)) AS recency,
           ceil(5 * cume_dist() OVER (ORDER BY orders)) AS frequency
    FROM store
),
segmented AS (
    SELECT *, CASE WHEN recency >= 4 AND frequency >= 4 THEN '1. Best: recent and frequent'
                   WHEN recency >= 3 AND frequency >= 3 THEN '2. Regular'
                   WHEN recency >= 3 THEN '3. Recent but seldom'
                   WHEN frequency >= 3 THEN '4. At risk: used to order often'
                   ELSE '5. Gone quiet' END AS segment
    FROM scored
)
SELECT substr(segment, 4) AS segment,
       count(*) AS customers,
       round(sum(revenue)) AS revenue,
       round(100 * sum(revenue) / sum(sum(revenue)) OVER (), 1) AS revenue_pct,
       round(avg(orders), 1) AS average_orders,
       round(median(days_since)) AS median_days_since_last_order
FROM segmented
GROUP BY segmented.segment
ORDER BY segmented.segment
