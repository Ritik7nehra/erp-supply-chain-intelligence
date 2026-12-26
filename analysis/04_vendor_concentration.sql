-- Title: How much do we depend on a few suppliers?
-- Skills: ranking, share of total and running share with window functions
WITH ranked AS (
    SELECT vendor_name, spend, rejection_rate,
           row_number() OVER (ORDER BY spend DESC, vendor_name) AS place,
           spend / sum(spend) OVER () AS share,
           sum(spend) OVER (ORDER BY spend DESC, vendor_name) / sum(spend) OVER () AS running_share
    FROM mfg_marts.mart_vendor_scorecard
)
SELECT place, vendor_name AS vendor,
       round(spend) AS spend,
       round(100 * share, 1) AS share_pct,
       round(100 * running_share, 1) AS running_share_pct,
       round(100 * rejection_rate, 2) AS rejected_pct,
       count(*) FILTER (WHERE running_share - share < 0.5) OVER () AS _vendors_for_half,
       count(*) OVER () AS _vendors
FROM ranked
ORDER BY place
LIMIT 10
