-- Title: What will run out before a new delivery can arrive?
-- Skills: joins, days of cover against lead time, filtering on a calculated rule
-- Note: Demand is a year of sales plus the parts inside what was sold. Stock already built into sub-assemblies is not counted.
WITH risk AS (
    SELECT i.material_id, i.description AS product,
           CASE i.procurement_type WHEN 'F' THEN 'Bought' ELSE 'Made' END AS source,
           i.on_hand, i.daily_demand, i.days_of_cover, i.stock_status,
           -- bought parts wait for the vendor, made parts for production
           CASE i.procurement_type WHEN 'F' THEN m.vendor_lead_days ELSE m.days_to_make END AS resupply_days
    FROM mfg_marts.mart_inventory_health i
    JOIN mfg_marts.dim_material m USING (material_id)
    WHERE i.daily_demand > 0
)
SELECT product, source,
       round(on_hand) AS on_hand,
       round(daily_demand, 1) AS daily_demand,
       round(days_of_cover, 1) AS days_of_cover,
       resupply_days,
       count(*) OVER () AS _products,
       count(*) FILTER (WHERE on_hand <= 0) OVER () AS _empty,
       count(*) FILTER (WHERE stock_status = 'Healthy') OVER () AS _healthy
FROM risk
WHERE days_of_cover < resupply_days
ORDER BY daily_demand DESC, material_id
LIMIT 10
